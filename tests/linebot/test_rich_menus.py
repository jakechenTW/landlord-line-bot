import struct

import httpx
import pytest
import respx

from apps.linebot.client import (
    LineConfigurationError,
    PermanentLineError,
    TemporaryLineError,
)
from apps.linebot.rich_menus import (
    MENU_SPECS,
    RICH_MENU_ALIASES,
    RichMenuAliasConflict,
    create_rich_menu,
    ensure_rich_menus,
    get_rich_menu_alias,
    link_rich_menu,
    rich_menu_asset_path,
    unlink_rich_menu,
    upload_rich_menu_image,
)


def test_menu_payloads_have_exact_labels_https_actions_and_bounds(settings):
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    settings.LIFF_APP_URL = ""

    landlord = MENU_SPECS["landlord"].payload()
    tenant = MENU_SPECS["tenant"].payload()
    combined = MENU_SPECS["combined"].payload()

    assert [area["action"]["label"] for area in landlord["areas"]] == [
        "總覽",
        "收租",
        "報修",
        "租約",
    ]
    assert [area["action"]["label"] for area in tenant["areas"]] == [
        "我的租約",
        "回報付款",
        "我要報修",
        "進度",
    ]
    assert "角色總覽" in [
        area["action"]["label"] for area in combined["areas"]
    ]
    for payload in (landlord, tenant, combined):
        assert payload["size"] == {"width": 2500, "height": 843}
        assert payload["selected"] is True
        assert all(
            area["action"]["uri"].startswith("https://rent.example.test/")
            for area in payload["areas"]
        )
        assert all(area["action"]["type"] == "uri" for area in payload["areas"])
        ordered = sorted(payload["areas"], key=lambda area: area["bounds"]["x"])
        assert ordered[0]["bounds"]["x"] == 0
        assert ordered[-1]["bounds"]["x"] + ordered[-1]["bounds"]["width"] == 2500
        assert all(area["bounds"]["y"] == 0 for area in ordered)
        assert all(area["bounds"]["height"] == 843 for area in ordered)
        assert all(
            left["bounds"]["x"] + left["bounds"]["width"]
            == right["bounds"]["x"]
            for left, right in zip(ordered, ordered[1:])
        )


@pytest.mark.parametrize("base_url", ["", "http://rent.example.test", "//evil.test"])
def test_menu_payload_rejects_non_https_base(settings, base_url):
    settings.PUBLIC_BASE_URL = base_url
    settings.LIFF_APP_URL = ""

    with pytest.raises(LineConfigurationError):
        MENU_SPECS["landlord"].payload()


@pytest.mark.parametrize("role", ["landlord", "tenant", "combined"])
def test_committed_assets_are_valid_line_pngs(role):
    path = rich_menu_asset_path(role)
    content = path.read_bytes()

    assert content[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", content[16:24])
    assert (width, height) == (2500, 843)
    assert len(content) <= 1024 * 1024


def test_aliases_are_stable_and_versioned():
    assert RICH_MENU_ALIASES == {
        "landlord": "rentbot-landlord-v1",
        "tenant": "rentbot-tenant-v1",
        "combined": "rentbot-combined-v1",
    }
    assert all(len(alias) <= 32 for alias in RICH_MENU_ALIASES.values())


def test_missing_configuration_fails_before_client_write(settings, monkeypatch):
    settings.LINE_CHANNEL_ACCESS_TOKEN = ""
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    monkeypatch.setattr(
        "apps.linebot.rich_menus.httpx.request",
        lambda *_args, **_kwargs: pytest.fail("HTTP must not run"),
    )

    with pytest.raises(LineConfigurationError):
        create_rich_menu(MENU_SPECS["landlord"].payload())


@respx.mock
def test_client_uses_json_and_data_hosts_with_five_second_timeout(
    settings, monkeypatch, tmp_path
):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "token"
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    image = tmp_path / "menu.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\nimage")
    calls = []
    real_request = httpx.request

    def recording_request(*args, **kwargs):
        calls.append((args, kwargs))
        return real_request(*args, **kwargs)

    monkeypatch.setattr("apps.linebot.rich_menus.httpx.request", recording_request)
    create_route = respx.post("https://api.line.me/v2/bot/richmenu").respond(
        200, json={"richMenuId": "menu-created"}
    )
    upload_route = respx.post(
        "https://api-data.line.me/v2/bot/richmenu/menu-created/content"
    ).respond(200)

    menu_id = create_rich_menu(MENU_SPECS["landlord"].payload())
    upload_rich_menu_image(rich_menu_id=menu_id, image_path=image)

    assert menu_id == "menu-created"
    assert create_route.called
    assert upload_route.called
    assert all(call[1]["timeout"] == 5.0 for call in calls)
    assert upload_route.calls.last.request.headers["content-type"] == "image/png"


@pytest.mark.parametrize(
    ("status", "error_type"),
    [(400, PermanentLineError), (404, PermanentLineError), (500, TemporaryLineError)],
)
@respx.mock
def test_client_classifies_http_errors(settings, status, error_type):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "token"
    respx.get(
        "https://api.line.me/v2/bot/richmenu/alias/rentbot-landlord-v1"
    ).respond(status)

    if status == 404:
        assert get_rich_menu_alias("rentbot-landlord-v1") is None
    else:
        with pytest.raises(error_type):
            get_rich_menu_alias("rentbot-landlord-v1")


@respx.mock
def test_client_classifies_transport_errors_as_temporary(settings):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "token"
    respx.get(
        "https://api.line.me/v2/bot/richmenu/alias/rentbot-landlord-v1"
    ).mock(side_effect=httpx.ConnectError("network detail"))

    with pytest.raises(TemporaryLineError, match="transport_error"):
        get_rich_menu_alias("rentbot-landlord-v1")


@pytest.mark.parametrize(
    ("status", "error_type"),
    [(400, PermanentLineError), (409, RichMenuAliasConflict)],
)
@respx.mock
def test_alias_creation_only_treats_conflict_as_race(
    settings, status, error_type
):
    from apps.linebot.rich_menus import create_rich_menu_alias

    settings.LINE_CHANNEL_ACCESS_TOKEN = "token"
    respx.post("https://api.line.me/v2/bot/richmenu/alias").respond(status)

    with pytest.raises(error_type) as raised:
        create_rich_menu_alias(
            alias="rentbot-landlord-v1",
            rich_menu_id="menu-candidate",
        )
    assert type(raised.value) is error_type


def test_ensure_reuses_existing_aliases_without_writes(settings, monkeypatch):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "token"
    existing = {
        alias: f"menu-{role}" for role, alias in RICH_MENU_ALIASES.items()
    }
    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_rich_menu_alias",
        lambda alias: existing[alias],
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.create_rich_menu",
        lambda *_args, **_kwargs: pytest.fail("existing aliases must not create"),
    )

    result = ensure_rich_menus()

    assert result.landlord == "menu-landlord"
    assert result.tenant == "menu-tenant"
    assert result.combined == "menu-combined"


def test_ensure_creates_uploads_and_aliases_each_menu(settings, monkeypatch):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "token"
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    created = []
    uploaded = []
    aliased = []
    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_rich_menu_alias", lambda _alias: None
    )

    def create(payload):
        created.append(payload)
        return f"menu-{len(created)}"

    monkeypatch.setattr("apps.linebot.rich_menus.create_rich_menu", create)
    monkeypatch.setattr(
        "apps.linebot.rich_menus.upload_rich_menu_image",
        lambda **kwargs: uploaded.append(kwargs),
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.create_rich_menu_alias",
        lambda **kwargs: aliased.append(kwargs),
    )

    result = ensure_rich_menus()

    assert result == ("menu-1", "menu-2", "menu-3")
    assert len(created) == len(uploaded) == len(aliased) == 3
    assert all(payload["size"] == {"width": 2500, "height": 843} for payload in created)


def test_alias_race_cleans_loser_and_refetches_winner(settings, monkeypatch):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "token"
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    lookups = iter(
        [
            None,
            "winner-landlord",
            None,
            "winner-tenant",
            None,
            "winner-combined",
        ]
    )
    candidates = iter(["loser-landlord", "loser-tenant", "loser-combined"])
    deleted = []
    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_rich_menu_alias",
        lambda _alias: next(lookups),
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.create_rich_menu",
        lambda _payload: next(candidates),
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.upload_rich_menu_image", lambda **_kwargs: None
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.create_rich_menu_alias",
        lambda **_kwargs: (_ for _ in ()).throw(RichMenuAliasConflict()),
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.delete_rich_menu",
        lambda menu_id: deleted.append(menu_id),
    )

    result = ensure_rich_menus()

    assert result == ("winner-landlord", "winner-tenant", "winner-combined")
    assert deleted == ["loser-landlord", "loser-tenant", "loser-combined"]


def test_link_and_unlink_accept_platform_noop_success(settings):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "token"
    with respx.mock:
        link = respx.post(
            "https://api.line.me/v2/bot/user/U123/richmenu/menu-1"
        ).respond(200)
        unlink = respx.delete(
            "https://api.line.me/v2/bot/user/U123/richmenu"
        ).respond(200)
        link_rich_menu(line_subject="U123", rich_menu_id="menu-1")
        unlink_rich_menu(line_subject="U123")
    assert link.called and unlink.called
