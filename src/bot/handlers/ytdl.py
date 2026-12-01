import multiprocessing
import os
import traceback

import yt_dlp
from loguru import logger
from telegram import Update
from telegram.ext import ContextTypes

from src.domain import config, dc, util

app_config = config.get_config()

YTDL_MAX_DOWNLOAD_TIME = float(app_config.get("TELEGRAM", "YTDL_MAX_DOWNLOAD_TIME"))

YTDL_OPTS = {
    "outtmpl": os.path.join(util.RESOURCES_DIR, "external", "%(id)s"),
    "merge_output_format": "mp4",
}

ydl = yt_dlp.YoutubeDL(YTDL_OPTS)

YTDL_DOWNLOAD_DIR = os.path.join(util.RESOURCES_DIR, "external")


def delete_downloads(video_id: str | None) -> None:
    """Remove everything yt-dlp wrote for this video.

    Covers the finished file and the partial/fragment files left when a
    download is killed for taking too long or the upload fails.
    """
    if not video_id:
        return
    try:
        leftovers = [f for f in os.listdir(YTDL_DOWNLOAD_DIR) if f.startswith(video_id)]
    except OSError:
        return
    util.delete_files(*(os.path.join(YTDL_DOWNLOAD_DIR, f) for f in leftovers))


async def handle(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    dc.log_command_usage("ytdl", update)

    try:
        message_text = update.message.text
        message_params = message_text.split(" ")

        video_url = message_params[1]
        logger.info("[ytdl] video_url={}", video_url)

        message = await update.message.reply_text("Downloading video via yt-dlp (^◡^)")

        video_id = None
        try:
            video_info = ydl.extract_info(video_url, download=False)
            video_id = video_info["id"]
            logger.debug("[ytdl] video_info={}", video_info)

            p_killed = False

            p = multiprocessing.Process(target=download_video, args=(video_url,))
            p.start()  # Process(...) is not yet running.

            p.join(YTDL_MAX_DOWNLOAD_TIME)

            # If thread is active
            if p.is_alive():
                logger.debug("[ytdl] killing process")

                p_killed = True

                # Terminate foo
                p.terminate()
                p.join()

            if p_killed:
                await message.edit_text(
                    "Download cancelled... took too long /(`⌒`メ)/ Try again with please (⌒_⌒;)"
                )
                return

            external_files = os.listdir(os.path.join(util.RESOURCES_DIR, "external"))
            video_file = next(
                (x for x in external_files if str(x).startswith(video_info["id"])),
                None,
            )

            if video_file is None:
                await message.edit_text("Failed to find downloaded video file!")
                return

            downloaded_video_path = os.path.join(util.RESOURCES_DIR, "external", video_file)

            caption = """
{}
URL: {}
""".format(
                video_info["title"],
                video_url,
            )

            logger.debug("[ytdl] replying to the request message with downloaded video")
            await message.edit_text("Uploading video (-.-)...zzz")
            with open(downloaded_video_path, "rb") as f:
                await update.message.reply_video(
                    timeout=5000,
                    video=f,
                    caption=caption,
                )

            await message.delete()

        except Exception as e:
            logger.error("[ytdl] Caught error in ytdl download e={}", e)
            await message.edit_text(f'Error downloading the video! ("" > _ < ;"" ) {e}')
            raise e

        finally:
            delete_downloads(video_id)

    except Exception as e:
        logger.warning(
            "Caught error in ytdl.handle. e={} traceback={}",
            e,
            traceback.format_exc(),
        )
        return


def download_video(video_url):
    logger.debug("[ytdl] starting download video_url={}", video_url)
    download_info = ydl.download([video_url])
    logger.debug("[ytdl] finished download download_info={}", download_info)

    return download_info
