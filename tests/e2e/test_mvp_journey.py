import base64
import os
from contextlib import contextmanager
from unittest.mock import Mock

import pytest
from playwright.sync_api import expect, sync_playwright

from apps.documents.storage import StoredObject


pytestmark = pytest.mark.django_db(transaction=True)


@contextmanager
def _allow_django_sync_in_playwright_loop():
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setenv("DJANGO_ALLOW_ASYNC_UNSAFE", "true")
        yield


@pytest.fixture(scope="module")
def browser():
    with _allow_django_sync_in_playwright_loop():
        with sync_playwright() as playwright:
            instance = playwright.chromium.launch()
            yield instance
            instance.close()


def test_async_unsafe_scope_restores_the_original_environment(monkeypatch):
    monkeypatch.delenv("DJANGO_ALLOW_ASYNC_UNSAFE", raising=False)

    assert "DJANGO_ALLOW_ASYNC_UNSAFE" not in os.environ
    with _allow_django_sync_in_playwright_loop():
        assert os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] == "true"
    assert "DJANGO_ALLOW_ASYNC_UNSAFE" not in os.environ


@pytest.fixture
def browser_users(django_user_model):
    return {
        subject: django_user_model.objects.create_user(
            line_subject=subject,
            display_name=display_name,
        )
        for subject, display_name in (
            ("browser-landlord", "瀏覽器房東"),
            ("browser-tenant", "瀏覽器房客"),
        )
    }


@pytest.fixture(autouse=True)
def local_browser_boundaries(monkeypatch):
    def stored_object(*, key, content, content_type):
        body = content.read()
        return StoredObject(
            key=key,
            size=len(body),
            content_type=content_type,
            sha256="a" * 64,
        )

    monkeypatch.setattr(
        "apps.leases.services.documents.store_private_file",
        Mock(side_effect=stored_object),
    )
    monkeypatch.setattr(
        "apps.maintenance.services.attachments.store_private_file",
        Mock(side_effect=stored_object),
    )
    monkeypatch.setattr(
        "apps.leases.services.invitations.schedule_rich_menu_assignment",
        Mock(),
    )


def _sign_in(page, base_url, subject):
    page.goto(f"{base_url}/__test__/identity")
    assert page.evaluate("window.location.origin") == base_url
    page.locator("input[name=line_subject]").fill(subject)
    page.get_by_role("button", name="Sign in").click()
    expect(page).to_have_url(f"{base_url}/app")


def test_two_users_complete_the_mvp_browser_journey(
    browser,
    live_server,
    browser_users,
):
    base_url = live_server.url
    # This isolated Chromium build reports an opaque Origin for local form
    # posts. Supply the exact same-origin live-server value; Django still
    # validates every CSRF token embedded by the real templates.
    context_options = {"extra_http_headers": {"Origin": base_url}}
    landlord_context = browser.new_context(**context_options)
    tenant_context = browser.new_context(**context_options)
    landlord = landlord_context.new_page()
    tenant = tenant_context.new_page()

    _sign_in(landlord, base_url, browser_users["browser-landlord"].line_subject)
    landlord.get_by_role("link", name="建立租約").click()
    landlord.locator("input[name=property_name]").fill("Playwright 驗收宅")
    landlord.locator("input[name=address]").fill("台北市信義路 100 號")
    landlord.locator("input[name=starts_on]").fill("2026-08-01")
    landlord.locator("input[name=ends_on]").fill("2027-07-31")
    landlord.locator("input[name=monthly_rent]").fill("18000")
    landlord.locator("input[name=deposit]").fill("36000")
    landlord.locator("input[name=due_day]").fill("5")
    landlord.get_by_role("button", name="建立").click()
    expect(landlord.get_by_role("heading", name="Playwright 驗收宅")).to_be_visible()
    lease_url = landlord.url

    landlord.get_by_role("link", name="查看租約文件").click()
    landlord.locator("input[type=file]").set_input_files(
        {
            "name": "signed-lease.pdf",
            "mimeType": "application/pdf",
            "buffer": b"%PDF-1.4\n1 0 obj\n%%EOF",
        }
    )
    landlord.locator("select[name=kind]").select_option("signed")
    landlord.get_by_role("button", name="Upload document").click()
    landlord.get_by_role("button", name="設為有效文件").click()
    expect(landlord.get_by_text("目前有效")).to_be_visible()

    landlord.goto(lease_url)
    landlord.get_by_role("button", name="邀請房客").click()
    invitation_code = landlord.locator("article.card code").nth(1).inner_text()

    _sign_in(tenant, base_url, browser_users["browser-tenant"].line_subject)
    tenant.goto(f"{base_url}/app/invitations/accept")
    tenant.locator("input[name=credential]").fill(invitation_code)
    tenant.get_by_role("button", name="加入租約").click()
    expect(tenant.get_by_role("heading", name="Playwright 驗收宅")).to_be_visible()
    tenant_lease_url = tenant.url
    assert tenant_lease_url == lease_url

    tenant.get_by_role("link", name="查看租約文件").click()
    expect(tenant.get_by_text("signed-lease.pdf")).to_be_visible()
    expect(tenant.get_by_text("目前有效")).to_be_visible()

    tenant.goto(tenant_lease_url)
    tenant.get_by_role("link", name="查看租金").click()
    first_report = tenant.locator("form").filter(
        has=tenant.get_by_role("button", name="回報付款")
    ).first
    first_report.locator("input[name=note]").fill("八月租金已轉帳")
    first_report.get_by_role("button", name="回報付款").click()
    expect(tenant.get_by_text("Pending confirmation").first).to_be_visible()

    landlord.goto(lease_url)
    landlord.get_by_role("link", name="查看租金").click()
    landlord.get_by_role("button", name="確認收款").first.click()
    expect(landlord.get_by_text("Paid").first).to_be_visible()

    tenant.goto(tenant_lease_url)
    tenant.get_by_role("link", name="查看報修").click()
    tenant.get_by_role("link", name="我要報修").click()
    tenant.locator("input[name=title]").fill("浴室天花板漏水")
    tenant.locator("textarea[name=description]").fill("下雨時持續滴水")
    tenant.locator("textarea[name=contact_window]").fill("週末下午")
    tenant.get_by_role("button", name="送出報修").click()
    expect(tenant.get_by_role("heading", name="浴室天花板漏水")).to_be_visible()
    maintenance_url = tenant.url

    tenant.locator("input[type=file]").set_input_files(
        {
            "name": "leak.png",
            "mimeType": "image/png",
            "buffer": base64.b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwC"
                "AAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
            ),
        }
    )
    tenant.get_by_role("button", name="上傳照片").click()
    expect(tenant.get_by_role("link", name="查看照片 1")).to_be_visible()

    landlord.goto(maintenance_url)
    landlord.locator("textarea[name=body]").fill("已聯絡水電師傅安排檢修")
    landlord.get_by_role("button", name="送出留言").click()
    expect(landlord.get_by_text("已聯絡水電師傅安排檢修")).to_be_visible()
    landlord.get_by_role("button", name="已受理").click()
    landlord.get_by_role("button", name="開始處理").click()
    landlord.get_by_role("button", name="標記完成").click()
    expect(landlord.get_by_text("已完成").first).to_be_visible()

    tenant.goto(maintenance_url)
    expect(tenant.get_by_text("已聯絡水電師傅安排檢修")).to_be_visible()
    tenant.get_by_role("button", name="要求重新開啟").click()
    expect(tenant.get_by_text("待處理").first).to_be_visible()

    landlord_context.close()
    tenant_context.close()
