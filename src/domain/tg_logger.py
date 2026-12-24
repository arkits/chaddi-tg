import traceback

from loguru import logger
from telegram.constants import ParseMode
from telegram.error import BadRequest

from src import bot
from src.domain import config

app_config = config.get_config()
LOGGING_CHAT_ID = app_config.get("TELEGRAM", "LOGGING_CHAT_ID")


async def log(message: str):
    try:
        bot_instance = bot.get_bot_instance()
        if bot_instance is None:
            raise Exception("Failed to get_bot_instance")

        text = message[:4096]
        try:
            await bot_instance.send_message(
                chat_id=LOGGING_CHAT_ID, text=text, parse_mode=ParseMode.MARKDOWN
            )
        except BadRequest as e:
            # Truncating can cut an entity in half, and tracebacks or commit messages can
            # contain Markdown of their own - an unformatted alert beats a lost one
            if "parse entities" not in str(e).lower():
                raise
            await bot_instance.send_message(chat_id=LOGGING_CHAT_ID, text=text)

    except Exception as e:
        logger.error(
            "Caught error in tg_logger.log. e={} traceback={}",
            e,
            traceback.format_exc(),
        )
