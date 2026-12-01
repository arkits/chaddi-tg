"""Handlers that write temp files must delete them even when they fail.

Before these fixes, /tynm, /dalle and /ytdl only deleted their files on the
success path, so every failed or timed-out upload left an image behind on prod.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from PIL import Image

from src.bot.handlers import dalle, tynm, ytdl
from src.domain import util


def make_png(path):
    Image.new("RGB", (20, 20), (255, 0, 0)).save(path, format="PNG")
    return path


@pytest.fixture
def tynm_dirs(tmp_path, monkeypatch):
    mlai = tmp_path / "mlai"
    external = tmp_path / "external"
    tynm_images = tmp_path / "tynm"
    for d in (mlai, external, tynm_images):
        d.mkdir()
    make_png(tynm_images / "a.png")
    make_png(tynm_images / "b.png")

    monkeypatch.setattr(tynm, "MLAI_RESOURCES_DIR", str(mlai))
    monkeypatch.setattr(tynm, "EXTERNAL_DIR", str(external))
    monkeypatch.setattr(tynm, "TYNM_IMAGES_DIR", str(tynm_images))
    return mlai, external


@pytest.fixture
def tynm_update():
    update = MagicMock()
    update.message.set_reaction = AsyncMock()
    update.message.reply_text = AsyncMock()
    update.message.reply_photo = AsyncMock(side_effect=TimeoutError("upload timed out"))
    update.message.chat.id = -100123
    update.message.message_id = 42
    return update


def test_delete_files_ignores_missing_and_none(tmp_path):
    existing = make_png(tmp_path / "a.png")

    util.delete_files(str(existing), str(tmp_path / "never-written.png"), None)

    assert not existing.exists()


def test_build_file_path_is_inside_the_mlai_dir(tynm_dirs):
    mlai, _ = tynm_dirs

    result = tynm.build_file_path({"file_id": "abc", "extension": ".png"}, "_tynm")

    # Was resources/mlaiabc_tynm.png - a sibling of the dir, not inside it
    assert result == str(mlai / "abc_tynm.png")


@pytest.mark.asyncio
async def test_tynm_photo_files_are_deleted_when_upload_fails(tynm_dirs, tynm_update):
    mlai, _ = tynm_dirs
    file = {"file_id": "photo1", "extension": ".png"}

    async def fake_acquire_file(update, context):
        make_png(tynm.build_file_path(file))
        return file

    tynm_update.message.reply_to_message.photo = [MagicMock()]
    poster = Image.new("RGBA", (20, 20))

    with (
        patch.object(tynm.dc, "log_command_usage"),
        patch.object(tynm, "acquire_file", side_effect=fake_acquire_file),
        patch.object(tynm, "add_fancy_border", side_effect=lambda img: img),
        patch.object(tynm, "add_thank_you_text", side_effect=lambda img: img),
        patch.object(tynm, "apply_modi_layout", return_value=poster),
        patch.object(tynm, "add_poster_decorations", side_effect=lambda img: img),
    ):
        await tynm.handle(tynm_update, MagicMock())

    tynm_update.message.reply_photo.assert_awaited_once()
    assert list(mlai.iterdir()) == []
    # Nothing written beside the dir either (the old resources/mlai<id>.png bug)
    assert sorted(p.name for p in mlai.parent.iterdir()) == ["external", "mlai", "tynm"]


@pytest.mark.asyncio
async def test_tynm_text_poster_is_deleted_when_upload_fails(tynm_dirs, tynm_update):
    _, external = tynm_dirs
    tynm_update.message.reply_to_message.photo = None

    with (
        patch.object(tynm.dc, "log_command_usage"),
        patch.object(tynm, "extract_reply_text", return_value="some text"),
        patch.object(
            tynm,
            "compose_text_reply_poster",
            AsyncMock(return_value=Image.new("RGBA", (20, 20))),
        ),
    ):
        await tynm.handle(tynm_update, MagicMock())

    tynm_update.message.reply_photo.assert_awaited_once()
    assert list(external.iterdir()) == []


@pytest.mark.asyncio
async def test_compose_deletes_unsplash_photo_even_when_composition_fails(tmp_path):
    unsplash = make_png(tmp_path / "unsplash.jpg")

    with (
        patch.object(tynm.util, "fetch_random_unsplash_photo_path", return_value=str(unsplash)),
        patch.object(tynm, "apply_modi_layout", side_effect=RuntimeError("boom")),
        pytest.raises(RuntimeError),
    ):
        await tynm.compose_text_reply_poster(
            MagicMock(), MagicMock(), "text", Image.new("RGBA", (20, 20)), None
        )

    assert not unsplash.exists()


@pytest.mark.asyncio
async def test_dalle_image_is_deleted_when_upload_fails(tmp_path):
    image = make_png(tmp_path / "dalle_1")
    update = MagicMock()
    update.message.text = "/dalle a very long prompt about chaddi"
    update.message.reply_text = AsyncMock()
    update.message.reply_photo = AsyncMock(side_effect=TimeoutError("upload timed out"))

    with (
        patch.object(dalle.dc, "log_command_usage"),
        patch.object(
            dalle.bakchod_dao,
            "get_or_create_bakchod_from_tg_user",
            return_value=MagicMock(metadata={"dalle": True}),
        ),
        patch.object(
            dalle.openai.Image, "create", return_value={"data": [{"url": "http://x"}]}, create=True
        ),
        patch.object(dalle.util, "acquire_external_resource", return_value=str(image)),
    ):
        await dalle.handle(update, MagicMock())

    update.message.reply_photo.assert_awaited_once()
    assert not image.exists()


def test_ytdl_delete_downloads_removes_only_that_videos_files(tmp_path, monkeypatch):
    monkeypatch.setattr(ytdl, "YTDL_DOWNLOAD_DIR", str(tmp_path))
    for name in ("vid123.mp4", "vid123.f137.mp4.part", "other.mp4"):
        (tmp_path / name).write_text("x")

    ytdl.delete_downloads("vid123")

    assert [p.name for p in tmp_path.iterdir()] == ["other.mp4"]


def test_ytdl_delete_downloads_without_video_id_is_a_no_op(tmp_path, monkeypatch):
    monkeypatch.setattr(ytdl, "YTDL_DOWNLOAD_DIR", str(tmp_path))
    (tmp_path / "keep.mp4").write_text("x")

    ytdl.delete_downloads(None)

    assert (tmp_path / "keep.mp4").exists()
