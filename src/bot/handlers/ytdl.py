import asyncio
import multiprocessing
import os
import shutil
import tempfile
import traceback

import yt_dlp
from loguru import logger
from telegram import Update
from telegram.constants import MessageLimit
from telegram.ext import ContextTypes

from src.domain import config, dc, util

app_config = config.get_config()

YTDL_MAX_DOWNLOAD_TIME = float(app_config.get("TELEGRAM", "YTDL_MAX_DOWNLOAD_TIME"))

YTDL_DOWNLOAD_DIR = os.path.join(util.RESOURCES_DIR, "external")

YTDL_OPTS = {
    "merge_output_format": "mp4",
    # A link to a video in a playlist means that video
    "noplaylist": True,
}

# The Bot API refuses uploads over 50MB
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
UPLOAD_TIMEOUT_SECONDS = 120


async def handle(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    dc.log_command_usage("ytdl", update)

    try:
        message_params = update.message.text.split()

        if len(message_params) < 2:
            await update.message.reply_text("Kya download karu? Try /ytdl <video url>")
            return

        video_url = message_params[1]
        logger.info("[ytdl] video_url={}", video_url)

        message = await update.message.reply_text("Downloading video via yt-dlp (^◡^)")

        # A directory per request, so cleaning up can't touch anyone else's files
        os.makedirs(YTDL_DOWNLOAD_DIR, exist_ok=True)
        work_dir = tempfile.mkdtemp(prefix="ytdl_", dir=YTDL_DOWNLOAD_DIR)
        try:
            video_info = await asyncio.to_thread(extract_info, video_url)

            if not await run_download(video_url, work_dir):
                await message.edit_text(
                    "Download cancelled... took too long /(`⌒`メ)/ Try again with please (⌒_⌒;)"
                )
                return

            video_path = find_video(work_dir)
            if video_path is None:
                await message.edit_text("Failed to find downloaded video file!")
                return

            size = os.path.getsize(video_path)
            if size > MAX_UPLOAD_BYTES:
                await message.edit_text(
                    f"That video is {size / (1024 * 1024):.0f} MB - "
                    f"Telegram only lets bots upload up to {MAX_UPLOAD_BYTES // (1024 * 1024)} MB"
                )
                return

            caption = f"{video_info.get('title') or ''}\nURL: {video_url}"

            logger.debug("[ytdl] replying to the request message with downloaded video")
            await message.edit_text("Uploading video (-.-)...zzz")
            with open(video_path, "rb") as f:
                await update.message.reply_video(
                    video=f,
                    caption=caption[: MessageLimit.CAPTION_LENGTH],
                    supports_streaming=True,
                    write_timeout=UPLOAD_TIMEOUT_SECONDS,
                    read_timeout=UPLOAD_TIMEOUT_SECONDS,
                )

            await message.delete()

        except Exception as e:
            logger.error("[ytdl] Caught error in ytdl download e={}", e)
            error_text = f'Error downloading the video! ("" > _ < ;"" ) {e}'
            await message.edit_text(error_text[: MessageLimit.MAX_TEXT_LENGTH])

        finally:
            shutil.rmtree(work_dir, ignore_errors=True)

    except Exception as e:
        logger.warning(
            "Caught error in ytdl.handle. e={} traceback={}",
            e,
            traceback.format_exc(),
        )


def extract_info(video_url: str) -> dict:
    with yt_dlp.YoutubeDL(YTDL_OPTS) as ydl:
        return ydl.extract_info(video_url, download=False)


async def run_download(video_url: str, work_dir: str) -> bool:
    """Download in a separate process, which can be killed. Returns False if it took too long."""
    process = multiprocessing.Process(target=download_video, args=(video_url, work_dir))
    process.start()

    await asyncio.to_thread(process.join, YTDL_MAX_DOWNLOAD_TIME)
    if not process.is_alive():
        return True

    logger.debug("[ytdl] killing process")
    process.terminate()
    await asyncio.to_thread(process.join)
    return False


def find_video(work_dir: str) -> str | None:
    """The finished download - yt-dlp leaves .part files behind when it fails."""
    files = [f for f in os.listdir(work_dir) if not f.endswith((".part", ".ytdl"))]
    return os.path.join(work_dir, files[0]) if files else None


def download_video(video_url: str, work_dir: str) -> None:
    logger.debug("[ytdl] starting download video_url={}", video_url)
    opts = {**YTDL_OPTS, "outtmpl": os.path.join(work_dir, "video.%(ext)s")}
    with yt_dlp.YoutubeDL(opts) as ydl:
        result = ydl.download([video_url])
    logger.debug("[ytdl] finished download result={}", result)
