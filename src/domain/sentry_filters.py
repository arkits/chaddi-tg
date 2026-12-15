import re

from telegram.error import BadRequest, NetworkError

# PTB's Updater logs every failed getUpdates call and then retries on its own,
# so a dropped connection or a 502 from Telegram is noise, not an incident.
POLLING_LOGGER = "telegram.ext.Updater"

# Telegram puts the bot token in every API URL (api.telegram.org/bot<token>/...),
# and Sentry's httpx integration records those URLs on spans and breadcrumbs
BOT_TOKEN_REGEX = re.compile(r"\d{6,}:[A-Za-z0-9_-]{30,}")
REDACTED = "<redacted>"

# A group admin muted the bot (or its permissions don't allow posting). Nothing to fix
# on our side. Handlers log this as text rather than attaching the exception, so match on
# Telegram's wording: "Not enough rights to send text messages to the chat"
NO_SEND_RIGHTS = "not enough rights to send"

DSN = "https://b28179ae59e491947ce4cb052ab4c3fc@o425745.ingest.us.sentry.io/4510605721141248"


def get_dsn(app_config) -> str | None:
    """Only report from configured instances, not from sandboxes running without a config."""
    if app_config.get("SENTRY", "ENVIRONMENT", fallback=None):
        return DSN
    return None


def scrub(value):
    """Recursively redact bot tokens from strings, dicts, lists and tuples."""
    if isinstance(value, str):
        return BOT_TOKEN_REGEX.sub(REDACTED, value)
    if isinstance(value, dict):
        return {key: scrub(item) for key, item in value.items()}
    if isinstance(value, list):
        return [scrub(item) for item in value]
    if isinstance(value, tuple):
        return tuple(scrub(item) for item in value)
    return value


def _is_missing_send_rights(event: dict, exc: BaseException | None) -> bool:
    logentry = event.get("logentry") or {}
    logged = logentry.get("formatted") or logentry.get("message") or ""
    return NO_SEND_RIGHTS in f"{logged} {exc or ''}".lower()


def before_send(event: dict, hint: dict) -> dict | None:
    """Drop errors we can't act on and redact tokens from the rest."""
    exc = (hint.get("exc_info") or (None, None, None))[1]

    if _is_missing_send_rights(event, exc):
        return None

    # BadRequest subclasses NetworkError in PTB, but it means we sent something
    # Telegram rejected - that one is worth seeing
    if (
        event.get("logger") == POLLING_LOGGER
        and isinstance(exc, NetworkError)
        and not isinstance(exc, BadRequest)
    ):
        return None

    return scrub(event)


def before_send_transaction(event: dict, hint: dict) -> dict:
    return scrub(event)


def before_breadcrumb(crumb: dict, hint: dict) -> dict:
    return scrub(crumb)


def before_send_log(log: dict, hint: dict) -> dict:
    return scrub(log)


def scrub_loguru_record(record: dict) -> None:
    """loguru patcher - keeps tokens out of the console, log files and PostHog."""
    record["message"] = scrub(record["message"])
