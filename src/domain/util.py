import json
import os
import random
import re
import uuid
from datetime import datetime

import en_core_web_sm
import pytz
import requests
from loguru import logger
from telegram import Update, User

from src.db import Bakchod, GroupMember

from . import config

app_config = config.get_config()


def parse_admin_ids(raw: str) -> set[str]:
    """The user ids in TG_ADMIN_USERS, eg. `["123", "456"]` or `123,456`.

    Has to be a collection of whole ids: checking against the raw string makes anyone
    whose id happens to be a substring of an admin's id an admin too.
    """
    return set(re.findall(r"\d+", str(raw or "")))


def normalize_username(username: str | None) -> str:
    """Bare lowercase username, for comparing. Config values are sometimes quoted."""
    return (username or "").strip().strip("\"'").lstrip("@").lower()


ADMIN_IDS = parse_admin_ids(app_config.get("TELEGRAM", "TG_ADMIN_USERS"))

# Load Spacy English Language Pack
nlp = en_core_web_sm.load()

ROKDA_STRING = "₹okda"
RESOURCES_DIR = "resources/"

IST_TIMEZONE = pytz.timezone("Asia/Kolkata")
UTC_TIMEZONE = pytz.timezone("UTC")
UNSPLASH_RANDOM_PHOTO_URL = "https://api.unsplash.com/photos/random"
UNSPLASH_ACCESS_KEY = app_config.get("UNSPLASH", "ACCESS_KEY", fallback=None)

# Read verbLookupTable on startup
with open("resources/verb-past-lookup.json") as verb_past_lookup_file:
    verb_past_lookup = json.loads(verb_past_lookup_file.read())


def pretty_print_rokda(r):
    return f"{round(r, 2):,}"


def get_verb_past_lookup():
    return verb_past_lookup


def get_nlp():
    return nlp


def extract_pretty_name_from_tg_user(user: User) -> str:
    if user.username is not None:
        return "@" + user.username
    elif user.first_name is not None:
        return user.first_name
    elif user.full_name is not None:
        return user.full_name
    elif user.id:
        return str(user.id)


def extract_pretty_name_from_bakchod(bakchod: Bakchod) -> str:
    if bakchod.username:
        return "@" + bakchod.username
    elif bakchod.pretty_name:
        return bakchod.pretty_name
    elif bakchod.tg_id:
        return str(bakchod.tg_id)
    else:
        return None


def delete_file(file):
    if os.path.exists(file):
        os.remove(file)
        logger.info("[util] deleted file! file={}", file)
    else:
        logger.warning("[util] unabled to delete... does not exist file={}", file)


def delete_files(*files: str | None) -> None:
    """Delete whichever of these files exist - for cleanup in `finally` blocks.

    Unlike delete_file, a path that was never created (the handler failed
    before writing it) is not worth a warning.
    """
    for file in files:
        if not file:
            continue
        try:
            os.remove(file)
            logger.debug("[util] deleted file={}", file)
        except FileNotFoundError:
            pass
        except OSError as e:
            logger.warning("[util] unable to delete file={} e={}", file, e)


def acquire_external_resource(resource_url, resource_name):
    resource_path = os.path.join(RESOURCES_DIR, "external", resource_name)

    if os.path.exists(resource_path):
        logger.info(
            "[acquire_external_resource] resource already exist. not dowloading - resource_path={}",
            resource_path,
        )

    else:
        logger.info("[acquire_external_resource] downloading resource_url={}", resource_url)

        r = requests.get(resource_url, allow_redirects=True, timeout=30)
        r.raise_for_status()  # Raise an exception for bad status codes

        # Ensure the directory exists
        os.makedirs(os.path.dirname(resource_path), exist_ok=True)

        with open(resource_path, "wb") as f:
            f.write(r.content)

        logger.info(
            "[acquire_external_resource] successfully downloaded resource_path={} size={} bytes",
            resource_path,
            len(r.content),
        )

    return resource_path


def build_unsplash_image_url(raw_url: str, width: int, height: int) -> str:
    separator = "&" if "?" in raw_url else "?"
    return f"{raw_url}{separator}w={width}&h={height}&fit=crop&fm=jpg"


def fetch_random_unsplash_photo_path(
    width: int,
    height: int,
    query: str = "nature,water,india",
) -> str | None:
    if not UNSPLASH_ACCESS_KEY or UNSPLASH_ACCESS_KEY == "YOUR_UNSPLASH_ACCESS_KEY":
        logger.warning("[fetch_random_unsplash_photo_path] Unsplash ACCESS_KEY not configured")
        return None

    headers = {
        "Authorization": f"Client-ID {UNSPLASH_ACCESS_KEY}",
        "Accept-Version": "v1",
    }
    orientation = "squarish" if width == height else "landscape"
    params = {
        "query": query,
        "orientation": orientation,
    }

    logger.info(
        "[fetch_random_unsplash_photo_path] fetching random photo query={} size={}x{}",
        query,
        width,
        height,
    )
    response = requests.get(
        UNSPLASH_RANDOM_PHOTO_URL,
        params=params,
        headers=headers,
        timeout=30,
    )
    response.raise_for_status()
    photo = response.json()

    image_url = build_unsplash_image_url(photo["urls"]["raw"], width, height)
    download_location = photo.get("links", {}).get("download_location")
    if download_location:
        try:
            requests.get(download_location, headers=headers, timeout=10)
        except Exception as e:
            logger.warning(
                "[fetch_random_unsplash_photo_path] failed to track Unsplash download e={}",
                e,
            )

    return acquire_external_resource(image_url, f"{uuid.uuid4()}.jpg")


def choose_random_element_from_list(input_list):
    try:
        random.seed()
        random_int = random.randint(0, len(input_list) - 1)
        return input_list[random_int]
    except Exception as e:
        logger.warning("Unable to seed random generator: {}", e)
        return input_list[0]


def pretty_time_delta(seconds):
    seconds = int(seconds)
    years, seconds = divmod(seconds, 31536000)  # 365 days
    days, seconds = divmod(seconds, 86400)
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    if years > 0:
        return f"{years}y {days}d {hours}h {minutes}m {seconds}s"
    elif days > 0:
        return f"{days}d {hours}h {minutes}m {seconds}s"
    elif hours > 0:
        return f"{hours}h {minutes}m {seconds}s"
    elif minutes > 0:
        return f"{minutes}m {seconds}s"
    else:
        return f"{seconds}s"


def get_random_bakchod_from_group(group_id: str, bakchod_id_to_avoid: str) -> Bakchod | None:
    """A random member of the group other than bakchod_id_to_avoid, if there is one."""
    groupmembers = [
        gm
        for gm in GroupMember.select().where(GroupMember.group_id == group_id).execute()
        if str(gm.bakchod_id) != str(bakchod_id_to_avoid)
    ]

    if not groupmembers:
        logger.warning("No other group members found for group_id={}", group_id)
        return None

    random_groupmember = choose_random_element_from_list(groupmembers)

    random_bakchod = Bakchod.get_by_id(random_groupmember.bakchod_id)
    logger.info("random_bakchod={}", random_bakchod.username)

    return random_bakchod


def is_admin_tg_user(user: User):
    return str(user.id) in ADMIN_IDS


def paywall_user(bakchod_id: str, cost):
    b = Bakchod.get_by_id(bakchod_id)

    if b is not None:
        if b.rokda < cost:
            logger.info("[paywall] {} doesn't have enough rokda cost={}", b.tg_id, cost)
            return False
        else:
            b.rokda = b.rokda - cost
            b.save()
            return True
    else:
        return False


def get_group_id_from_update(update: Update):
    group_id = None

    try:
        # Handle both message and edited_message updates
        message = update.message or update.edited_message
        if (
            message is not None
            and message.chat is not None
            and (
                (message.chat.id is not None and message.chat.type == "group")
                or message.chat.type == "supergroup"
            )
        ):
            group_id = message.chat.id
    except Exception:
        pass

    return group_id


def normalize_datetime(dt: datetime):
    dt = UTC_TIMEZONE.localize(dt) if dt.tzinfo is None else dt.astimezone(UTC_TIMEZONE)
    return dt.astimezone(IST_TIMEZONE)


def extract_magic_word(target_message):
    doc = get_nlp()(target_message)

    # the types on pos that we care about - refer to https://universaldependencies.org/docs/u/pos/
    accepted_pos_types = ["VERB", "NOUN", "PROPN", "ADJ", "ADV"]

    # Create a dict for storing the tokens sorted by pos types
    tokens_sorted = {}
    for pos_type in accepted_pos_types:
        tokens_sorted[pos_type] = []

    for token in doc:
        for pos_type in accepted_pos_types:
            # logger.debug("token={} - pos={}", token, token.pos_)

            if token.pos_ == pos_type:
                if pos_type == "VERB":
                    tokens_sorted[pos_type].append(token.lemma_)
                else:
                    tokens_sorted[pos_type].append(token.text)

    # remove the key from the dict if it's empty
    # need to use list(), or else python will complain
    for sorted_key in list(tokens_sorted.keys()):
        if len(tokens_sorted[sorted_key]) == 0:
            tokens_sorted.pop(sorted_key, None)

    logger.debug("[extract_magic_word] tokens_sorted={}", tokens_sorted)

    if len(tokens_sorted.keys()) == 0:
        logger.info("[extract_magic_word] tokens_sorted.keys() was zero!")
        return None

    # choose which pos_type to use...
    magic_pos_type = next(iter(tokens_sorted.keys()))
    logger.debug("[extract_magic_word] magic_pos_type={}", magic_pos_type)

    # choose magic word...
    magic_word = choose_random_element_from_list(tokens_sorted[magic_pos_type])

    return magic_word


def parse_command_args(text: str) -> list[str]:
    """
    Parse command arguments from message text.
    Returns list of arguments split by spaces.
    """
    return text.split(" ")


def extract_command_arg(text: str, index: int) -> str | None:
    """
    Extract a specific command argument by index.
    Returns None if index is out of range.
    """
    args = parse_command_args(text)
    try:
        return args[index]
    except IndexError:
        return None


def get_metadata_value(metadata: dict | None, key: str, default=None):
    """
    Safely get a value from metadata dict with default fallback.
    """
    if metadata is None:
        return default
    return metadata.get(key, default)


def set_metadata_value(metadata: dict | None, key: str, value) -> dict:
    """
    Safely set a value in metadata dict, creating dict if None.
    Returns the updated metadata dict.
    """
    if metadata is None:
        metadata = {}
    metadata[key] = value
    return metadata


def append_to_metadata_list(metadata: dict | None, key: str, value) -> dict:
    """
    Append a value to a list in metadata dict.
    Creates list if doesn't exist, creates dict if None.
    Returns the updated metadata dict.
    """
    if metadata is None:
        metadata = {}

    if key not in metadata or metadata[key] is None:
        metadata[key] = []
    elif not isinstance(metadata[key], list):
        metadata[key] = [metadata[key]]

    if value not in metadata[key]:
        metadata[key].append(value)

    return metadata


def remove_from_metadata_list(metadata: dict | None, key: str, value) -> dict | None:
    """
    Remove a value from a list in metadata dict.
    Returns the updated metadata dict or None if metadata was None.
    """
    if metadata is None or key not in metadata or metadata[key] is None:
        return metadata

    if isinstance(metadata[key], list) and value in metadata[key]:
        metadata[key].remove(value)
        if not metadata[key]:
            del metadata[key]

    return metadata
