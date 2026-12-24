import inspect
import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from telegram import Message, Update
from telegram.ext import ContextTypes

from src.bot.handlers import ytdl


@pytest.fixture
def status_message():
    return MagicMock(edit_text=AsyncMock(), delete=AsyncMock())


@pytest.fixture
def mock_update(status_message):
    update = MagicMock(spec=Update)
    update.message = MagicMock(spec=Message)
    update.message.text = "/ytdl https://youtube.com/watch?v=test123"
    update.message.reply_text = AsyncMock(return_value=status_message)
    return update


@pytest.fixture
def mock_context():
    return MagicMock(spec=ContextTypes.DEFAULT_TYPE)


@pytest.fixture(autouse=True)
def download_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(ytdl, "YTDL_DOWNLOAD_DIR", str(tmp_path))
    (tmp_path / "someone-elses-file").write_text("x")
    with (
        patch.object(ytdl.dc, "log_command_usage"),
        patch.object(ytdl, "extract_info", return_value={"id": "s", "title": "Test Video"}),
    ):
        yield tmp_path
    # Nothing left behind, and nobody else's files touched
    assert os.listdir(tmp_path) == ["someone-elses-file"]


def fake_download(files: dict[str, bytes]):
    async def run_download(video_url, work_dir):
        for name, content in files.items():
            with open(os.path.join(work_dir, name), "wb") as f:
                f.write(content)
        return True

    return patch.object(ytdl, "run_download", run_download)


@pytest.mark.asyncio
async def test_handle_success(mock_update, mock_context, status_message):
    with fake_download({"video.f137.mp4.part": b"partial", "video.mp4": b"video"}):
        await ytdl.handle(mock_update, mock_context)

    mock_update.message.reply_video.assert_awaited_once()
    kwargs = mock_update.message.reply_video.call_args.kwargs
    assert kwargs["video"].name.endswith("video.mp4")
    assert "Test Video" in kwargs["caption"]
    # Used to pass `timeout`, which PTB dropped - so no upload ever worked
    inspect.signature(Message.reply_video).bind(mock_update.message, **kwargs)
    status_message.delete.assert_awaited_once()


@pytest.mark.asyncio
async def test_handle_upload_failure(mock_update, mock_context, status_message):
    mock_update.message.reply_video.side_effect = TimeoutError("upload timed out")

    with fake_download({"video.mp4": b"video"}):
        await ytdl.handle(mock_update, mock_context)

    assert "upload timed out" in status_message.edit_text.call_args.args[0]


@pytest.mark.asyncio
async def test_handle_too_big(mock_update, mock_context, status_message, monkeypatch):
    monkeypatch.setattr(ytdl, "MAX_UPLOAD_BYTES", 3)

    with fake_download({"video.mp4": b"video"}):
        await ytdl.handle(mock_update, mock_context)

    mock_update.message.reply_video.assert_not_called()
    assert "Telegram only lets bots upload" in status_message.edit_text.call_args.args[0]


@pytest.mark.asyncio
async def test_handle_without_url(mock_update, mock_context):
    mock_update.message.text = "/ytdl"

    await ytdl.handle(mock_update, mock_context)

    assert "/ytdl <video url>" in mock_update.message.reply_text.call_args.args[0]


@pytest.mark.asyncio
async def test_handle_timeout(mock_update, mock_context, status_message):
    with patch.object(ytdl.multiprocessing, "Process") as mock_process:
        mock_process.return_value.is_alive.return_value = True

        await ytdl.handle(mock_update, mock_context)

        mock_process.return_value.terminate.assert_called_once()

    assert "cancelled" in status_message.edit_text.call_args.args[0].lower()
