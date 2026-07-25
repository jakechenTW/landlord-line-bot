import struct

import httpx
import pytest
import respx

from scripts.generate_rich_menu_assets import (
    ASSET_LABELS,
    FONT_PATH,
    LICENSE_PATH,
    generate_all,
)
from apps.linebot.client import (
    LineConfigurationError,
    PermanentLineError,
    TemporaryLineError,
)
from apps.linebot.rich_menus import (
    MANAGED_MENU_NAMES,
    MENU_SPECS,
    RICH_MENU_ALIASES,
    RichMenuAliasCreationError,
    RichMenuSummary,
    create_rich_menu,
    create_rich_menu_alias,
    ensure_rich_menus,
    get_rich_menu_alias,
    link_rich_menu,
    list_rich_menus,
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


def test_assets_use_exact_traditional_chinese_labels_and_bundled_font(settings):
    assert ASSET_LABELS == {
        "landlord": ("總覽", "收租", "報修", "租約"),
        "tenant": ("我的租約", "回報付款", "我要報修", "進度"),
        "combined": (
            "角色總覽",
            "房東總覽",
            "收租",
            "我的租約",
            "回報付款",
        ),
    }
    assert FONT_PATH.is_file()
    assert LICENSE_PATH.is_file()
    assert FONT_PATH.is_relative_to(settings.BASE_DIR)


@pytest.mark.parametrize("role", ["landlord", "tenant", "combined"])
def test_assets_regenerate_byte_identically_in_a_temp_directory(tmp_path, role):
    generate_all(output_dir=tmp_path)

    assert (tmp_path / f"{role}-v1.png").read_bytes() == (
        rich_menu_asset_path(role).read_bytes()
    )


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


def test_ensure_validates_public_origin_before_orphan_cleanup(settings, monkeypatch):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "token"
    settings.PUBLIC_BASE_URL = ""
    settings.LIFF_APP_URL = ""
    monkeypatch.setattr(
        "apps.linebot.rich_menus.httpx.request",
        lambda *_args, **_kwargs: pytest.fail("HTTP must not run"),
    )

    with pytest.raises(LineConfigurationError):
        ensure_rich_menus()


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


@respx.mock
def test_alias_creation_exposes_line_bad_request_for_conditional_refetch(settings):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "token"
    respx.post("https://api.line.me/v2/bot/richmenu/alias").respond(400)

    with pytest.raises(RichMenuAliasCreationError):
        create_rich_menu_alias(
            alias="rentbot-landlord-v1",
            rich_menu_id="menu-candidate",
        )


@respx.mock
def test_alias_creation_does_not_treat_409_as_a_race(settings):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "token"
    respx.post("https://api.line.me/v2/bot/richmenu/alias").respond(409)

    with pytest.raises(PermanentLineError) as raised:
        create_rich_menu_alias(
            alias="rentbot-landlord-v1",
            rich_menu_id="menu-candidate",
        )

    assert type(raised.value) is PermanentLineError


@respx.mock
def test_list_rich_menus_returns_ids_and_names(settings):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "token"
    respx.get("https://api.line.me/v2/bot/richmenu/list").respond(
        200,
        json={
            "richmenus": [
                {
                    "richMenuId": "menu-landlord",
                    "name": MANAGED_MENU_NAMES["landlord"],
                    "size": {"width": 2500, "height": 843},
                    "areas": [],
                },
                {
                    "richMenuId": "menu-foreign",
                    "name": "created by another integration",
                },
            ]
        },
    )

    assert list_rich_menus() == [
        RichMenuSummary("menu-landlord", MANAGED_MENU_NAMES["landlord"]),
        RichMenuSummary("menu-foreign", "created by another integration"),
    ]


def test_ensure_reuses_existing_aliases_without_writes(settings, monkeypatch):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "token"
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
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
    monkeypatch.setattr(
        "apps.linebot.rich_menus.list_rich_menus",
        lambda: [],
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
    aliases = {alias: None for alias in RICH_MENU_ALIASES.values()}
    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_rich_menu_alias",
        lambda alias: aliases[alias],
    )
    monkeypatch.setattr("apps.linebot.rich_menus.list_rich_menus", lambda: [])

    def create(payload):
        created.append(payload)
        return f"menu-{len(created)}"

    monkeypatch.setattr("apps.linebot.rich_menus.create_rich_menu", create)
    monkeypatch.setattr(
        "apps.linebot.rich_menus.upload_rich_menu_image",
        lambda **kwargs: uploaded.append(kwargs),
    )

    def create_alias(**kwargs):
        aliased.append(kwargs)
        aliases[kwargs["alias"]] = kwargs["rich_menu_id"]

    monkeypatch.setattr(
        "apps.linebot.rich_menus.create_rich_menu_alias",
        create_alias,
    )

    result = ensure_rich_menus()

    assert result == ("menu-1", "menu-2", "menu-3")
    assert len(created) == len(uploaded) == len(aliased) == 3
    assert all(payload["size"] == {"width": 2500, "height": 843} for payload in created)


def test_alias_400_refetches_winner_and_cleans_loser(settings, monkeypatch):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "token"
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    lookups = {alias: 0 for alias in RICH_MENU_ALIASES.values()}
    winners = {
        RICH_MENU_ALIASES["landlord"]: "winner-landlord",
        RICH_MENU_ALIASES["tenant"]: "winner-tenant",
        RICH_MENU_ALIASES["combined"]: "winner-combined",
    }
    candidates = iter(["loser-landlord", "loser-tenant", "loser-combined"])
    deleted = []
    def get_alias(alias):
        lookups[alias] += 1
        return None if lookups[alias] == 1 else winners[alias]

    monkeypatch.setattr("apps.linebot.rich_menus.get_rich_menu_alias", get_alias)
    monkeypatch.setattr(
        "apps.linebot.rich_menus.create_rich_menu",
        lambda _payload: next(candidates),
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.upload_rich_menu_image", lambda **_kwargs: None
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.create_rich_menu_alias",
        lambda **_kwargs: (_ for _ in ()).throw(RichMenuAliasCreationError()),
    )
    monkeypatch.setattr("apps.linebot.rich_menus.list_rich_menus", lambda: [])
    monkeypatch.setattr(
        "apps.linebot.rich_menus.delete_rich_menu",
        lambda menu_id: deleted.append(menu_id),
    )

    result = ensure_rich_menus()

    assert result == ("winner-landlord", "winner-tenant", "winner-combined")
    assert deleted == ["loser-landlord", "loser-tenant", "loser-combined"]


def test_alias_400_without_winner_remains_permanent_and_cleans_candidate(
    settings, monkeypatch
):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "token"
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    deleted = []
    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_rich_menu_alias",
        lambda _alias: None,
    )
    monkeypatch.setattr("apps.linebot.rich_menus.list_rich_menus", lambda: [])
    monkeypatch.setattr(
        "apps.linebot.rich_menus.create_rich_menu",
        lambda _payload: "invalid-candidate",
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.upload_rich_menu_image",
        lambda **_kwargs: None,
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.create_rich_menu_alias",
        lambda **_kwargs: (_ for _ in ()).throw(
            RichMenuAliasCreationError("permanent_http_status")
        ),
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.delete_rich_menu",
        lambda menu_id: deleted.append(menu_id),
    )

    with pytest.raises(RichMenuAliasCreationError):
        ensure_rich_menus()

    assert deleted == ["invalid-candidate"]


def test_alias_400_does_not_delete_candidate_when_it_is_the_refetched_winner(
    settings, monkeypatch
):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "token"
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    aliases = {
        RICH_MENU_ALIASES["landlord"]: None,
        RICH_MENU_ALIASES["tenant"]: "winner-tenant",
        RICH_MENU_ALIASES["combined"]: "winner-combined",
    }
    deleted = []
    monkeypatch.setattr("apps.linebot.rich_menus.list_rich_menus", lambda: [])
    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_rich_menu_alias",
        lambda alias: aliases[alias],
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.create_rich_menu",
        lambda _payload: "candidate-landlord",
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.upload_rich_menu_image",
        lambda **_kwargs: None,
    )

    def create_alias(**kwargs):
        aliases[kwargs["alias"]] = kwargs["rich_menu_id"]
        raise RichMenuAliasCreationError("permanent_http_status")

    monkeypatch.setattr(
        "apps.linebot.rich_menus.create_rich_menu_alias",
        create_alias,
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.delete_rich_menu",
        lambda menu_id: deleted.append(menu_id),
    )

    assert ensure_rich_menus().landlord == "candidate-landlord"
    assert deleted == []


def test_ensure_deletes_managed_orphans_but_not_winners_or_foreign_menus(
    settings, monkeypatch
):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "token"
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    aliases = {
        RICH_MENU_ALIASES["landlord"]: "winner-landlord",
        RICH_MENU_ALIASES["tenant"]: "winner-tenant",
        RICH_MENU_ALIASES["combined"]: "winner-combined",
    }
    menus = [
        RichMenuSummary("winner-landlord", MANAGED_MENU_NAMES["landlord"]),
        RichMenuSummary("orphan-landlord", MANAGED_MENU_NAMES["landlord"]),
        RichMenuSummary("winner-tenant", MANAGED_MENU_NAMES["tenant"]),
        RichMenuSummary("winner-combined", MANAGED_MENU_NAMES["combined"]),
        RichMenuSummary("legacy-orphan", "租屋管家 landlord v1"),
        RichMenuSummary("foreign", "another integration"),
    ]
    deleted = []
    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_rich_menu_alias",
        lambda alias: aliases[alias],
    )
    monkeypatch.setattr("apps.linebot.rich_menus.list_rich_menus", lambda: menus)

    def delete(menu_id):
        deleted.append(menu_id)
        menus[:] = [menu for menu in menus if menu.rich_menu_id != menu_id]

    monkeypatch.setattr(
        "apps.linebot.rich_menus.delete_rich_menu",
        delete,
    )

    assert ensure_rich_menus() == (
        "winner-landlord",
        "winner-tenant",
        "winner-combined",
    )
    assert deleted == ["orphan-landlord", "legacy-orphan"]


def test_failed_candidate_cleanup_is_rediscovered_by_next_ensure(
    settings, monkeypatch
):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "token"
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    aliases = {
        RICH_MENU_ALIASES["landlord"]: None,
        RICH_MENU_ALIASES["tenant"]: "winner-tenant",
        RICH_MENU_ALIASES["combined"]: "winner-combined",
    }
    remote_menus = []
    attempts = iter(["orphan-landlord", "winner-landlord"])
    cleanup_fails = True

    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_rich_menu_alias",
        lambda alias: aliases[alias],
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.list_rich_menus",
        lambda: list(remote_menus),
    )

    def create(_payload):
        menu_id = next(attempts)
        remote_menus.append(
            RichMenuSummary(menu_id, MANAGED_MENU_NAMES["landlord"])
        )
        return menu_id

    def upload(**kwargs):
        if kwargs["rich_menu_id"] == "orphan-landlord":
            raise TemporaryLineError("upload_failed")

    def delete(menu_id):
        nonlocal cleanup_fails
        if cleanup_fails:
            raise TemporaryLineError("cleanup_failed")
        remote_menus[:] = [
            menu for menu in remote_menus if menu.rich_menu_id != menu_id
        ]

    def alias(*, alias, rich_menu_id):
        aliases[alias] = rich_menu_id

    monkeypatch.setattr("apps.linebot.rich_menus.create_rich_menu", create)
    monkeypatch.setattr(
        "apps.linebot.rich_menus.upload_rich_menu_image",
        upload,
    )
    monkeypatch.setattr("apps.linebot.rich_menus.delete_rich_menu", delete)
    monkeypatch.setattr(
        "apps.linebot.rich_menus.create_rich_menu_alias",
        alias,
    )

    with pytest.raises(TemporaryLineError, match="cleanup_failed"):
        ensure_rich_menus()
    assert [menu.rich_menu_id for menu in remote_menus] == ["orphan-landlord"]

    cleanup_fails = False
    assert ensure_rich_menus().landlord == "winner-landlord"
    assert [menu.rich_menu_id for menu in remote_menus] == ["winner-landlord"]


def test_concurrent_reconciliation_never_deletes_an_aliased_winner(
    settings, monkeypatch
):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "token"
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    aliases = {
        RICH_MENU_ALIASES["landlord"]: "winner-landlord",
        RICH_MENU_ALIASES["tenant"]: "winner-tenant",
        RICH_MENU_ALIASES["combined"]: "winner-combined",
    }
    initial_menus = [
        RichMenuSummary("winner-landlord", MANAGED_MENU_NAMES["landlord"]),
        RichMenuSummary("winner-tenant", MANAGED_MENU_NAMES["tenant"]),
        RichMenuSummary("winner-combined", MANAGED_MENU_NAMES["combined"]),
    ]
    final_menus = [
        RichMenuSummary("stale-landlord", MANAGED_MENU_NAMES["landlord"]),
        RichMenuSummary("winner-landlord", MANAGED_MENU_NAMES["landlord"]),
        RichMenuSummary("winner-tenant", MANAGED_MENU_NAMES["tenant"]),
        RichMenuSummary("winner-combined", MANAGED_MENU_NAMES["combined"]),
    ]
    deleted = []
    calls = 0

    def get_alias(alias):
        nonlocal calls
        calls += 1
        if calls > 3 and alias == RICH_MENU_ALIASES["landlord"]:
            return "stale-landlord"
        return aliases[alias]

    monkeypatch.setattr("apps.linebot.rich_menus.get_rich_menu_alias", get_alias)
    menu_lists = iter([initial_menus, final_menus])
    monkeypatch.setattr(
        "apps.linebot.rich_menus.list_rich_menus",
        lambda: next(menu_lists),
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.delete_rich_menu",
        lambda menu_id: deleted.append(menu_id),
    )

    result = ensure_rich_menus()

    assert result.landlord == "stale-landlord"
    assert "stale-landlord" not in deleted
    assert deleted == ["winner-landlord"]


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
