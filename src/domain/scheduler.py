import datetime
import html
import json
import random
import time

import peewee
import pytz
from loguru import logger
from telegram.constants import ParseMode
from telegram.ext import ContextTypes, JobQueue

from src.bot.handlers.errors import is_cant_send_error
from src.bot.handlers.remind import build_job_name, reminder_handler
from src.db import Group, Quote, ScheduledJob
from src.domain import util

RECENT_QUOTE_WINDOW_SECONDS = 14 * 24 * 60 * 60

# Reminders that came due while the bot was down are still sent if they're at most this late
MAX_REMINDER_LATENESS_SECONDS = 24 * 60 * 60
# Give the bot a moment to finish starting before sending overdue reminders
OVERDUE_REMINDER_DELAY_SECONDS = 1


def reschedule_saved_jobs(job_queue: JobQueue):
    """Queue the reminders saved in the DB again after a restart.

    Reminders that came due while the bot was down are sent right away, unless they're
    so old that they'd only be confusing.
    """
    current_time = int(time.time())
    rescheduled_count = 0
    skipped_count = 0

    for sj in list(ScheduledJob.select()):
        try:
            job_context = sj.job_context
            due_seconds = job_context["reminder_time"] - current_time
            job_name = build_job_name(
                job_context["chat_id"],
                job_context["from_bakchod_id"],
                job_context["job_id"],
            )
        except (KeyError, TypeError) as e:
            # One malformed row shouldn't stop the bot from starting
            logger.error("Can't reschedule malformed job job_id={} e={!r}", sj.job_id, e)
            skipped_count += 1
            continue

        if due_seconds < -MAX_REMINDER_LATENESS_SECONDS:
            logger.warning(
                "Dropping stale job job_name={} due_seconds={}",
                job_name,
                due_seconds,
            )
            sj.delete_instance()
            skipped_count += 1
            continue

        job_queue.run_once(
            reminder_handler,
            max(due_seconds, OVERDUE_REMINDER_DELAY_SECONDS),
            data=json.dumps(job_context),
            name=job_name,
        )

        logger.info("Re-scheduled job_name={} job_context={}", job_name, job_context)
        rescheduled_count += 1

    logger.info(
        "Job rescheduling complete: rescheduled={} skipped={}",
        rescheduled_count,
        skipped_count,
    )


def _prune_recent_quotes(recent_quotes: dict, now: int) -> dict:
    cutoff = now - RECENT_QUOTE_WINDOW_SECONDS
    return {
        quote_id: posted_at for quote_id, posted_at in recent_quotes.items() if posted_at > cutoff
    }


async def daily_post_callback(context: ContextTypes.DEFAULT_TYPE):
    logger.info("Running daily post job")

    groups = Group.select()
    enabled_groups = [g for g in groups if g.metadata and g.metadata.get("good_morning_enabled")]

    if not enabled_groups:
        logger.info("No groups have good morning enabled")
        return

    greetings = [
        "Good morning!",
        "Rise and shine!",
        "Top of the morning to you!",
        "Wakey wakey, eggs and bakey!",
        "Good morning, sunshine!",
        "Subah ho gayi mamu!",
    ]

    now = int(time.time())

    for group in enabled_groups:
        greeting = random.choice(greetings)

        recent_quotes = _prune_recent_quotes(group.metadata.get("recent_quote_ids", {}), now)

        # Get a random quote from this group, avoiding ones posted in the past 2 weeks
        quote = (
            Quote.select()
            .where(Quote.quoted_in_group == group, Quote.quote_id.not_in(list(recent_quotes)))
            .order_by(peewee.fn.Random())
            .limit(1)
            .first()
        )

        if not quote:
            # Every quote for this group was posted recently (or the pool is exhausted) -
            # better to repeat a quote than send none.
            quote = (
                Quote.select()
                .where(Quote.quoted_in_group == group)
                .order_by(peewee.fn.Random())
                .limit(1)
                .first()
            )

        message_text = f"🌅 {greeting}\n\n"
        if quote:
            author_name = util.extract_pretty_name_from_bakchod(quote.author_bakchod) or "Unknown"
            # Escape HTML entities to prevent parsing errors
            # Quotes of media have no text
            escaped_quote_text = html.escape(quote.text or "")
            escaped_author_name = html.escape(author_name)
            quote_date = quote.created.strftime("%d %b %Y")
            message_text += (
                f'💬 <i>"{escaped_quote_text}"</i>\n\n— {escaped_author_name}, {quote_date}'
            )

        try:
            await context.bot.send_message(
                chat_id=group.group_id, text=message_text, parse_mode=ParseMode.HTML
            )
            logger.info(f"Sent daily post to group {group.name} ({group.group_id})")

            if quote:
                recent_quotes[quote.quote_id] = now
                group.metadata["recent_quote_ids"] = recent_quotes
                group.save()
        except Exception as e:
            if not is_cant_send_error(e):
                logger.error(f"Failed to send daily post to group {group.name}: {e}")
                continue

            # The bot is no longer able to reach this chat (kicked, chat deleted, etc.).
            # Disable the job for this group so it doesn't fail again every day.
            logger.warning(
                f"Disabling good_morning for group {group.name} ({group.group_id}) "
                f"after unrecoverable send failure: {e}"
            )
            group.metadata["good_morning_enabled"] = False
            group.save()


def schedule_daily_posts(job_queue: JobQueue):
    # IST is UTC+5:30
    ist = pytz.timezone("Asia/Kolkata")
    # Schedule for 8:00 AM IST
    daily_time = datetime.time(hour=8, minute=0, tzinfo=ist)

    job_queue.run_daily(daily_post_callback, time=daily_time, name="daily_good_morning")
    logger.info("Scheduled daily good morning job for 8:00 AM IST")
