import datetime
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from starlette.testclient import TestClient

import src.bot  # noqa: F401 - import before src.server to avoid a circular import
import src.db as db_module
from src.db import Bakchod, Group, GroupMember
from src.server import fastapi_app
from src.server.routes import api_routes
from src.server.routes.api_routes import PatchMetadataParams, apply_metadata_patch


def body(response):
    return json.loads(response.body)


@pytest.fixture
def seeded_db():
    """Real rows in the in-memory SQLite test database."""
    now = datetime.datetime.now()
    rows = [
        Bakchod.create(tg_id="111", username="alice", pretty_name="Alice A", updated=now),
        Bakchod.create(tg_id="222", username="bob", pretty_name="Bobby", updated=now),
        Group.create(group_id="-100123", name="Chaddi HQ", created=now, updated=now),
        Group.create(group_id="-100456", name="Other Group", created=now, updated=now),
        # A private chat logged before DMs got names
        Group.create(group_id="111", name=None, created=now, updated=now),
    ]
    GroupMember.create(bakchod="111", group="-100123")
    GroupMember.create(bakchod="111", group="111")
    yield
    GroupMember.delete().execute()
    for row in reversed(rows):
        row.delete_instance()


def test_jsonb_fields_get_a_fresh_dict_and_no_gin_index():
    # A shared dict default leaked /ai CommandUsage keys into new bakchods and groups
    for call in db_module.BinaryJSONField.call_args_list:
        assert call.kwargs["index"] is False
        assert call.kwargs["default"] in (dict, None)


def test_apply_metadata_patch_sets_and_unsets_keys_without_touching_others():
    original = {"some_flag": False, "sutta_ittr": 3, "user_message": "stray"}
    patch_params = PatchMetadataParams(set={"some_flag": True}, unset=["user_message"])

    result = apply_metadata_patch(original, patch_params)

    assert result == {"some_flag": True, "sutta_ittr": 3}
    assert original == {"some_flag": False, "sutta_ittr": 3, "user_message": "stray"}


def test_apply_metadata_patch_handles_missing_metadata():
    assert apply_metadata_patch(None, PatchMetadataParams(set={"a": 1})) == {"a": 1}


@pytest.mark.asyncio
async def test_get_groups_names_private_chats_after_the_user(seeded_db):
    response = await api_routes.get_api_groups(MagicMock(), page_number=1)

    groups = {g["group_id"]: g for g in body(response)["groups"]}
    assert groups["111"]["name"] == "@alice"
    assert groups["111"]["chat_type"] == "private"
    assert groups["-100123"]["name"] == "Chaddi HQ"
    assert groups["-100123"]["chat_type"] == "group"


@pytest.mark.asyncio
async def test_get_groups_search_matches_group_name(seeded_db):
    response = await api_routes.get_api_groups(MagicMock(), search="hq")

    data = body(response)
    assert [g["group_id"] for g in data["groups"]] == ["-100123"]
    assert data["total_groups"] == 1


@pytest.mark.asyncio
async def test_get_groups_search_matches_dm_user(seeded_db):
    response = await api_routes.get_api_groups(MagicMock(), search="alice")

    assert [g["group_id"] for g in body(response)["groups"]] == ["111"]


@pytest.mark.asyncio
async def test_get_groups_filters_by_chat_type(seeded_db):
    groups_only = body(await api_routes.get_api_groups(MagicMock(), chat_type="group"))
    private_only = body(await api_routes.get_api_groups(MagicMock(), chat_type="private"))

    assert {g["group_id"] for g in groups_only["groups"]} == {"-100123", "-100456"}
    assert [g["group_id"] for g in private_only["groups"]] == ["111"]


@pytest.mark.asyncio
async def test_get_bakchods_search(seeded_db):
    by_name = body(await api_routes.get_api_bakchods(MagicMock(), search="bobby"))
    by_username = body(await api_routes.get_api_bakchods(MagicMock(), search="@alice"))
    by_id = body(await api_routes.get_api_bakchods(MagicMock(), search="22"))

    assert [b["tg_id"] for b in by_name["bakchods"]] == ["222"]
    assert [b["tg_id"] for b in by_username["bakchods"]] == ["111"]
    assert [b["tg_id"] for b in by_id["bakchods"]] == ["222"]
    assert by_name["total_bakchods"] == 1


@pytest.mark.asyncio
async def test_get_bakchod_groups_returns_the_bakchods_groups(seeded_db):
    response = await api_routes.get_api_bakchod_groups(MagicMock(), "111")

    assert response.status_code == 200
    groups = {g["group_id"]: g for g in body(response)}
    assert set(groups) == {"-100123", "111"}
    assert groups["111"]["name"] == "@alice"
    assert groups["111"]["chat_type"] == "private"


@pytest.mark.asyncio
async def test_group_send_message_awaits_the_bot():
    bot_instance = MagicMock()
    bot_instance.send_message = AsyncMock()

    with (
        patch.object(api_routes.Group, "get_by_id", return_value=MagicMock()),
        patch.object(api_routes.bot, "get_bot_instance", return_value=bot_instance),
    ):
        response = await api_routes.post_api_group_send_message(
            MagicMock(), "-100123", api_routes.SendMessageToGroupParams(message="hi")
        )

    assert response.status_code == 200
    bot_instance.send_message.assert_awaited_once_with(chat_id="-100123", text="hi")


@pytest.mark.asyncio
async def test_patch_bakchod_metadata_rereads_and_saves():
    bakchod = MagicMock()
    bakchod.metadata = {"last_time_gambled": "2026-11-30T10:00:00", "user_message": "stray"}

    with patch.object(api_routes.Bakchod, "get_by_id", return_value=bakchod):
        response = await api_routes.post_api_patch_bakchod_metadata(
            MagicMock(),
            "111",
            PatchMetadataParams(set={"some_flag": True}, unset=["user_message"]),
        )

    assert response.status_code == 200
    assert bakchod.metadata == {"last_time_gambled": "2026-11-30T10:00:00", "some_flag": True}
    bakchod.save.assert_called_once()


@pytest.mark.asyncio
async def test_patch_group_metadata_404s_for_unknown_group():
    with patch.object(api_routes.Group, "get_by_id", side_effect=api_routes.DoesNotExist()):
        response = await api_routes.post_api_patch_group_metadata(
            MagicMock(), "-1", PatchMetadataParams(set={"a": 1})
        )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_dashboard_activity_only_counts_recent_messages(seeded_db):
    from src.db import Message

    now = datetime.datetime.now()
    old = now - datetime.timedelta(days=api_routes.ACTIVITY_WINDOW_DAYS + 5)
    rows = [
        # Bob in Other Group was busiest - but long ago
        *[
            Message.create(message_id=str(i), time_sent=old, from_bakchod="222", to_id="-100456")
            for i in range(5)
        ],
        *[
            Message.create(message_id=f"r{i}", time_sent=now, from_bakchod="111", to_id="-100123")
            for i in range(2)
        ],
        # A busier DM must not win "most active group"
        *[
            Message.create(message_id=f"d{i}", time_sent=now, from_bakchod="111", to_id="111")
            for i in range(3)
        ],
    ]
    api_routes.activity_cache.clear()

    try:
        data = body(await api_routes.get_dashboard_activity(MagicMock()))
    finally:
        for row in rows:
            row.delete_instance()
        api_routes.activity_cache.clear()

    assert data["window_days"] == api_routes.ACTIVITY_WINDOW_DAYS
    assert data["most_active_bakchod"]["username"] == "alice"
    assert data["most_active_bakchod"]["message_count"] == 5
    assert data["most_active_group"] == {"name": "Chaddi HQ", "message_count": 2}
    assert data["latest_message_time"] is not None


@pytest.mark.asyncio
async def test_get_bakchod_details_404s_for_unknown_id():
    response = await api_routes.get_api_bakchod_details(None, "nope")
    assert response.status_code == 404


def test_hourly_commands_end_with_the_current_hour():
    with patch.object(api_routes, "CommandUsage") as mock_usage:
        select = mock_usage.select.return_value.where.return_value.group_by.return_value
        select.order_by.return_value = []
        mock_usage.executed_at.__ge__ = MagicMock()
        hours = [h["hour"] for h in api_routes._compute_commands_hourly()]

    assert len(set(hours)) == 24
    assert hours[-1] == datetime.datetime.now().strftime("%H:00")


def test_api_does_not_allow_other_origins():
    """The API has no login - any website could use it through a visitor's browser."""
    client = TestClient(fastapi_app)
    headers = {"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}

    assert "access-control-allow-origin" not in client.get("/api/health", headers=headers).headers
    preflight = client.options("/api/bot/send_msg", headers=headers)
    assert "access-control-allow-origin" not in preflight.headers
