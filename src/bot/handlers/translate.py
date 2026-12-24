import html
import traceback

from googletrans import Translator
from loguru import logger
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from src.domain import dc

translator = Translator()

# Leaves room for the footer in Telegram's 4096 character limit
MAX_TRANSLATION_LENGTH = 4000


async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        dc.log_command_usage("translate", update)

        if update.message.reply_to_message is None:
            logger.debug(
                "[translate] user didn't reply to another user",
            )
            await update.message.reply_text(
                "Try replying to a message with `/translate` to translate it to English",
                parse_mode=ParseMode.MARKDOWN,
            )
            return

        # Extract target language from command params
        target_language = None

        params = update.message.text.split()
        if len(params) > 1:
            target_language = params[1]

        if target_language is None:
            target_language = "en"

        # Extract text_to_translate from various possible sources
        text_to_translate = None
        if update.message.reply_to_message.text:
            text_to_translate = update.message.reply_to_message.text
        elif update.message.reply_to_message.caption:
            text_to_translate = update.message.reply_to_message.caption

        if text_to_translate is None:
            logger.warning(
                "[translate] Failed to extract text to translate text_to_translate={}",
                text_to_translate,
            )
            await update.message.reply_text(
                "Failed to extract text to translate :(",
                parse_mode=ParseMode.MARKDOWN,
            )
            return
        else:
            logger.debug(
                "[translate] text_to_translate={} target_language={}",
                text_to_translate,
                target_language,
            )

        try:
            translated = await translator.translate(text=text_to_translate, dest=target_language)
            logger.info("[translate] translated={}", translated)

            # HTML, as escaping is reliable - a stray _ or * in the text would break Markdown
            reply_text = f"""
{html.escape(str(translated.text)[:MAX_TRANSLATION_LENGTH])}

<pre>i Translated from {translated.src.upper()} to {translated.dest.upper()}</pre>
"""

            await update.message.reply_text(reply_text, parse_mode=ParseMode.HTML)

        except Exception as e:
            logger.error(
                "[translate] Caught error in googletrans text_to_translate={} e={}",
                text_to_translate,
                traceback.format_exc(),
            )

            await update.message.reply_text(
                f"Failed to translate :( googletrans error={e}",
            )

    except Exception as e:
        logger.error(
            "Caught Error in translate.handle - {} \n {}",
            e,
            traceback.format_exc(),
        )
        return
