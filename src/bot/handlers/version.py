import html

from loguru import logger
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from src.domain import dc, util, version


async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE, log_to_dc=True):
    if util.is_admin_tg_user(update.message.from_user):
        if log_to_dc:
            dc.log_command_usage("version", update)

        response = get_chaddi_version()
        logger.info("[version] returning response='{}'", response)

        await update.message.reply_text(response, parse_mode=ParseMode.HTML)


def get_chaddi_version():
    v = version.get_version()

    response = """
<b>chaddi-tg version:</b> {}
<b>Commit ID:</b> {}
<b>Commit Message:</b> {}
<b>Commit Time:</b> {}
<b>Time Started:</b> {}
<b>Uptime:</b> {}
""".format(
        v["semver"],
        v["git_commit_id"],
        # Commit messages are free text - full of _ and * and `
        html.escape(v["git_commit_message"]),
        v["git_commit_time"],
        v["time_service_started"],
        v["pretty_uptime"],
    )

    return response
