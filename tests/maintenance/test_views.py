from unittest.mock import Mock

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.http import Http404
from django.test import Client, RequestFactory
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.audit.models import AuditEvent
from apps.leases.models import Lease
from apps.maintenance.models import (
    MaintenanceAttachment,
    MaintenanceComment,
    MaintenanceRequest,
    MaintenanceStatusEvent,
)
from apps.maintenance.services.requests import InvalidMaintenanceTransition
from apps.maintenance.views import request_list
from apps.notifications.models import NotificationDelivery


pytestmark = pytest.mark.django_db


def list_url(lease):
    return reverse("app-maintenance-list", args=[lease.id])


def create_url(lease):
    return reverse("app-maintenance-create", args=[lease.id])


def detail_url(request):
    return reverse("app-maintenance-detail", args=[request.id])


def download_url(attachment):
    return reverse(
        "app-maintenance-attachment-download",
        args=[attachment.request_id, attachment.id],
    )


@pytest.mark.parametrize("route", ["list", "create", "detail"])
def test_maintenance_pages_require_login(
    client, maintenance_lease, maintenance_request, route
):
    url = {
        "list": list_url(maintenance_lease),
        "create": create_url(maintenance_lease),
        "detail": detail_url(maintenance_request),
    }[route]

    response = client.get(url)

    assert response.status_code == 302
    assert "/app/login" in response.url


def test_tenant_list_is_traditional_chinese_and_shows_create(
    client, maintenance_request, maintenance_users
):
    client.force_login(maintenance_users["tenant"])

    response = client.get(list_url(maintenance_request.lease))

    content = response.content.decode()
    assert response.status_code == 200
    assert "報修紀錄" in content
    assert "我要報修" in content
    assert "廚房漏水" in content
    assert "待處理" in content


def test_landlord_list_hides_create_action(
    client, maintenance_request, maintenance_users
):
    client.force_login(maintenance_users["landlord"])

    response = client.get(list_url(maintenance_request.lease))

    assert response.status_code == 200
    assert "廚房漏水" in response.content.decode()
    assert "我要報修" not in response.content.decode()


def test_empty_list_has_clear_empty_state(
    client, maintenance_request, maintenance_users
):
    MaintenanceRequest.objects.filter(pk=maintenance_request.pk).delete()
    client.force_login(maintenance_users["tenant"])

    response = client.get(list_url(maintenance_request.lease))

    assert response.status_code == 200
    assert "目前沒有報修紀錄" in response.content.decode()


@pytest.mark.parametrize("page", ["list", "create", "detail"])
@pytest.mark.parametrize("actor_name", ["outsider", "removed"])
def test_unrelated_and_removed_users_receive_non_enumerating_404(
    client,
    maintenance_request,
    maintenance_users,
    page,
    actor_name,
):
    client.force_login(maintenance_users[actor_name])
    url = {
        "list": list_url(maintenance_request.lease),
        "create": create_url(maintenance_request.lease),
        "detail": detail_url(maintenance_request),
    }[page]

    assert client.get(url).status_code == 404


def test_inactive_member_is_filtered_before_lease_fetch(
    maintenance_request, maintenance_users
):
    factory = RequestFactory()
    request = factory.get(list_url(maintenance_request.lease))
    request.user = maintenance_users["inactive"]

    with pytest.raises(Http404):
        request_list(request, lease_id=maintenance_request.lease_id)


@pytest.mark.parametrize(
    ("role", "status", "shown", "hidden"),
    [
        ("landlord", "pending", "已受理", "要求重新開啟"),
        ("landlord", "accepted", "開始處理", "要求重新開啟"),
        ("landlord", "in_progress", "標記完成", "要求重新開啟"),
        ("landlord", "completed", "關閉報修", "要求重新開啟"),
        ("landlord", "closed", None, "要求重新開啟"),
        ("tenant", "pending", None, "已受理"),
        ("tenant", "accepted", None, "開始處理"),
        ("tenant", "in_progress", None, "標記完成"),
        ("tenant", "completed", "要求重新開啟", "關閉報修"),
        ("tenant", "closed", "要求重新開啟", "關閉報修"),
    ],
)
def test_detail_action_matrix_is_server_derived(
    client,
    maintenance_request,
    maintenance_users,
    role,
    status,
    shown,
    hidden,
):
    MaintenanceRequest.objects.filter(pk=maintenance_request.pk).update(status=status)
    client.force_login(maintenance_users[role])

    response = client.get(detail_url(maintenance_request))

    content = response.content.decode()
    assert response.status_code == 200
    if shown is None:
        assert 'value="transition"' not in content
    else:
        assert shown in content
        assert 'value="transition"' in content
    assert hidden not in content


@pytest.mark.parametrize("lease_status", [Lease.Status.ENDED, Lease.Status.CANCELLED])
def test_read_only_lease_keeps_pages_viewable_without_mutation_forms(
    client, maintenance_request, maintenance_users, lease_status
):
    Lease.objects.filter(pk=maintenance_request.lease_id).update(status=lease_status)
    client.force_login(maintenance_users["tenant"])

    listing = client.get(list_url(maintenance_request.lease))
    detail = client.get(detail_url(maintenance_request))
    create = client.get(create_url(maintenance_request.lease))
    post = client.post(
        detail_url(maintenance_request),
        {"action": "comment", "body": "不能新增"},
    )

    assert listing.status_code == detail.status_code == 200
    assert "我要報修" not in listing.content.decode()
    assert "租約已結束，目前僅供查閱" in detail.content.decode()
    assert 'method="post"' not in detail.content.decode().lower()
    assert create.status_code == 404
    assert post.status_code == 403
    assert MaintenanceComment.objects.count() == 0


def test_create_page_is_tenant_only(client, maintenance_request, maintenance_users):
    client.force_login(maintenance_users["tenant"])
    assert client.get(create_url(maintenance_request.lease)).status_code == 200

    client.force_login(maintenance_users["landlord"])
    assert client.get(create_url(maintenance_request.lease)).status_code == 404


def test_create_post_calls_service_and_uses_prg(
    client, maintenance_request, maintenance_users, monkeypatch
):
    create = Mock(return_value=maintenance_request)
    monkeypatch.setattr("apps.maintenance.views.create_request", create)
    client.force_login(maintenance_users["tenant"])

    response = client.post(
        create_url(maintenance_request.lease),
        {
            "title": "浴室排水",
            "description": "洗澡時積水",
            "contact_window": "晚上七點後",
        },
    )

    assert response.status_code == 302
    assert response.url == detail_url(maintenance_request)
    call = create.call_args.kwargs
    assert call["lease"].id == maintenance_request.lease_id
    assert call["actor"] == maintenance_users["tenant"]
    assert call["title"] == "浴室排水"
    assert call["description"] == "洗澡時積水"
    assert call["contact_window"] == "晚上七點後"


def test_invalid_create_renders_safe_400_without_calling_service(
    client, maintenance_request, maintenance_users, monkeypatch
):
    create = Mock()
    monkeypatch.setattr("apps.maintenance.views.create_request", create)
    client.force_login(maintenance_users["tenant"])

    response = client.post(
        create_url(maintenance_request.lease),
        {"title": " ", "description": "", "contact_window": ""},
    )

    assert response.status_code == 400
    assert "請檢查報修內容" in response.content.decode()
    create.assert_not_called()


def test_comment_post_calls_service_and_uses_prg(
    client, maintenance_request, maintenance_users, monkeypatch
):
    add = Mock()
    monkeypatch.setattr("apps.maintenance.views.add_comment", add)
    client.force_login(maintenance_users["tenant"])

    response = client.post(
        detail_url(maintenance_request),
        {"action": "comment", "body": "今天更嚴重"},
    )

    assert response.status_code == 302
    assert response.url == detail_url(maintenance_request)
    call = add.call_args.kwargs
    assert call["request"].id == maintenance_request.id
    assert call["actor"] == maintenance_users["tenant"]
    assert call["body"] == "今天更嚴重"


def test_attachment_post_calls_service_and_uses_prg(
    client, maintenance_request, maintenance_users, monkeypatch
):
    add = Mock()
    monkeypatch.setattr("apps.maintenance.views.add_attachment", add)
    client.force_login(maintenance_users["landlord"])
    photo = SimpleUploadedFile("leak.png", b"image", content_type="image/png")

    response = client.post(
        detail_url(maintenance_request),
        {"action": "attachment", "file": photo},
    )

    assert response.status_code == 302
    assert response.url == detail_url(maintenance_request)
    call = add.call_args.kwargs
    assert call["request"].id == maintenance_request.id
    assert call["actor"] == maintenance_users["landlord"]
    assert call["file"].name == "leak.png"


@pytest.mark.parametrize(
    ("role", "source", "expected_target"),
    [
        ("landlord", "pending", "accepted"),
        ("landlord", "accepted", "in_progress"),
        ("landlord", "in_progress", "completed"),
        ("landlord", "completed", "closed"),
        ("tenant", "completed", "pending"),
        ("tenant", "closed", "pending"),
    ],
)
def test_transition_post_ignores_posted_target_and_calls_service_with_server_target(
    client,
    maintenance_request,
    maintenance_users,
    monkeypatch,
    role,
    source,
    expected_target,
):
    MaintenanceRequest.objects.filter(pk=maintenance_request.pk).update(status=source)
    transition = Mock()
    monkeypatch.setattr("apps.maintenance.views.transition_request", transition)
    client.force_login(maintenance_users[role])

    response = client.post(
        detail_url(maintenance_request),
        {
            "action": "transition",
            "target_status": "closed" if expected_target != "closed" else "pending",
            "role": "landlord",
        },
    )

    assert response.status_code == 302
    call = transition.call_args.kwargs
    assert call["actor"] == maintenance_users[role]
    assert call["request"].status == source
    assert call["target_status"] == expected_target


def test_unknown_or_disallowed_action_returns_safe_400_without_side_effects(
    client, maintenance_request, maintenance_users, monkeypatch
):
    services = [Mock(), Mock(), Mock()]
    monkeypatch.setattr("apps.maintenance.views.add_comment", services[0])
    monkeypatch.setattr("apps.maintenance.views.add_attachment", services[1])
    monkeypatch.setattr("apps.maintenance.views.transition_request", services[2])
    baseline = (
        MaintenanceComment.objects.count(),
        MaintenanceAttachment.objects.count(),
        MaintenanceStatusEvent.objects.count(),
        AuditEvent.objects.count(),
        NotificationDelivery.objects.count(),
    )
    client.force_login(maintenance_users["tenant"])

    response = client.post(
        detail_url(maintenance_request),
        {"action": "delete_request", "request_id": maintenance_request.id},
    )

    assert response.status_code == 400
    assert "無法辨識這個操作" in response.content.decode()
    assert all(not service.called for service in services)
    assert (
        MaintenanceComment.objects.count(),
        MaintenanceAttachment.objects.count(),
        MaintenanceStatusEvent.objects.count(),
        AuditEvent.objects.count(),
        NotificationDelivery.objects.count(),
    ) == baseline


@pytest.mark.parametrize(
    ("action", "exception", "status", "message", "secret"),
    [
        (
            "transition",
            InvalidMaintenanceTransition("database status secret"),
            400,
            "狀態已變更，請重新確認",
            "database status secret",
        ),
        (
            "attachment",
            RuntimeError("bucket/key/internal-secret"),
            503,
            "照片上傳暫時無法使用",
            "bucket/key/internal-secret",
        ),
    ],
)
def test_service_failures_render_sanitized_errors(
    client,
    maintenance_request,
    maintenance_users,
    monkeypatch,
    action,
    exception,
    status,
    message,
    secret,
):
    client.force_login(maintenance_users["landlord"])
    if action == "transition":
        monkeypatch.setattr(
            "apps.maintenance.views.transition_request",
            Mock(side_effect=exception),
        )
        data = {"action": action}
    else:
        monkeypatch.setattr(
            "apps.maintenance.views.add_attachment",
            Mock(side_effect=exception),
        )
        data = {
            "action": action,
            "file": SimpleUploadedFile(
                "leak.png",
                b"image",
                content_type="image/png",
            ),
        }

    response = client.post(detail_url(maintenance_request), data)

    content = response.content.decode()
    assert response.status_code == status
    assert message in content
    assert secret not in content


def test_get_requests_have_no_side_effects(
    client, maintenance_request, maintenance_users
):
    client.force_login(maintenance_users["tenant"])
    baseline = (
        MaintenanceRequest.objects.count(),
        MaintenanceComment.objects.count(),
        MaintenanceAttachment.objects.count(),
        MaintenanceStatusEvent.objects.count(),
        AuditEvent.objects.count(),
        NotificationDelivery.objects.count(),
    )

    for url in (
        list_url(maintenance_request.lease),
        create_url(maintenance_request.lease),
        detail_url(maintenance_request),
    ):
        assert client.get(url).status_code == 200

    assert (
        MaintenanceRequest.objects.count(),
        MaintenanceComment.objects.count(),
        MaintenanceAttachment.objects.count(),
        MaintenanceStatusEvent.objects.count(),
        AuditEvent.objects.count(),
        NotificationDelivery.objects.count(),
    ) == baseline


def test_detail_post_is_csrf_protected(
    maintenance_request, maintenance_users, monkeypatch
):
    add = Mock()
    monkeypatch.setattr("apps.maintenance.views.add_comment", add)
    csrf_client = Client(enforce_csrf_checks=True)
    csrf_client.force_login(maintenance_users["tenant"])
    page = csrf_client.get(detail_url(maintenance_request))
    token = page.cookies["csrftoken"].value

    rejected = csrf_client.post(
        detail_url(maintenance_request),
        {"action": "comment", "body": "測試"},
    )
    accepted = csrf_client.post(
        detail_url(maintenance_request),
        {
            "action": "comment",
            "body": "測試",
            "csrfmiddlewaretoken": token,
        },
        HTTP_X_CSRFTOKEN=token,
    )

    assert rejected.status_code == 403
    assert accepted.status_code == 302
    add.assert_called_once()


def test_detail_escapes_all_user_supplied_text(
    client, maintenance_request, maintenance_users
):
    attack = '<script>alert("xss")</script>'
    MaintenanceRequest.objects.filter(pk=maintenance_request.pk).update(
        title=attack,
        description=attack,
        contact_window=attack,
    )
    maintenance_users["landlord"].display_name = attack
    maintenance_users["landlord"].save(update_fields=["display_name"])
    MaintenanceComment.objects.create(
        request=maintenance_request,
        author=maintenance_users["landlord"],
        body=attack,
    )
    MaintenanceStatusEvent.objects.create(
        request=maintenance_request,
        actor=maintenance_users["landlord"],
        from_status="pending",
        to_status="accepted",
    )
    client.force_login(maintenance_users["tenant"])

    response = client.get(detail_url(maintenance_request))

    content = response.content.decode()
    assert attack not in content
    assert "&lt;script&gt;" in content
    assert content.count("&lt;script&gt;") >= 5


def test_timeline_comments_and_attachments_render_in_order_without_storage_keys(
    client, maintenance_request, maintenance_users
):
    first_comment = MaintenanceComment.objects.create(
        request=maintenance_request,
        author=maintenance_users["tenant"],
        body="第一則留言",
    )
    second_comment = MaintenanceComment.objects.create(
        request=maintenance_request,
        author=maintenance_users["landlord"],
        body="第二則留言",
    )
    first_event = MaintenanceStatusEvent.objects.create(
        request=maintenance_request,
        actor=maintenance_users["landlord"],
        from_status="pending",
        to_status="accepted",
    )
    second_event = MaintenanceStatusEvent.objects.create(
        request=maintenance_request,
        actor=maintenance_users["landlord"],
        from_status="accepted",
        to_status="in_progress",
    )
    attachment = MaintenanceAttachment.objects.create(
        request=maintenance_request,
        uploaded_by=maintenance_users["tenant"],
        storage_key="leases/private/secret-key",
        content_type="image/png",
        size=123,
        sha256="0" * 64,
    )
    client.force_login(maintenance_users["tenant"])

    response = client.get(detail_url(maintenance_request))

    content = response.content.decode()
    assert content.index(first_comment.body) < content.index(second_comment.body)
    assert content.index("待處理 → 已受理") < content.index("已受理 → 處理中")
    assert download_url(attachment) in content
    assert attachment.storage_key not in content
    assert str(first_event.id) not in content
    assert str(second_event.id) not in content


def test_attachment_download_is_constrained_then_redirected_with_private_headers(
    client, maintenance_request, maintenance_users, monkeypatch
):
    attachment = MaintenanceAttachment.objects.create(
        request=maintenance_request,
        uploaded_by=maintenance_users["tenant"],
        storage_key="leases/private/secret-key",
        content_type="image/jpeg",
        size=123,
        sha256="0" * 64,
    )
    download = Mock(return_value="https://storage.example/signed")
    monkeypatch.setattr("apps.maintenance.views.attachment_download_url", download)
    client.force_login(maintenance_users["landlord"])

    response = client.get(download_url(attachment))

    assert response.status_code == 302
    assert response.url == "https://storage.example/signed"
    assert response["Cache-Control"] == "private, no-store"
    assert response["Referrer-Policy"] == "no-referrer"
    assert download.call_args.kwargs == {
        "attachment": attachment,
        "actor": maintenance_users["landlord"],
    }


@pytest.mark.parametrize("status", [Lease.Status.ENDED, Lease.Status.CANCELLED])
def test_read_only_lease_keeps_historical_attachment_download_available(
    client,
    maintenance_request,
    maintenance_users,
    monkeypatch,
    status,
):
    attachment = MaintenanceAttachment.objects.create(
        request=maintenance_request,
        uploaded_by=maintenance_users["tenant"],
        storage_key="leases/private/historical-key",
        content_type="image/jpeg",
        size=123,
        sha256="0" * 64,
    )
    Lease.objects.filter(pk=maintenance_request.lease_id).update(status=status)
    monkeypatch.setattr(
        "apps.maintenance.views.attachment_download_url",
        Mock(return_value="https://storage.example/historical"),
    )
    client.force_login(maintenance_users["landlord"])

    response = client.get(download_url(attachment))

    assert response.status_code == 302
    assert response.url == "https://storage.example/historical"


def test_unauthorized_attachment_download_is_404_before_service(
    client, maintenance_request, maintenance_users, monkeypatch
):
    attachment = MaintenanceAttachment.objects.create(
        request=maintenance_request,
        uploaded_by=maintenance_users["tenant"],
        storage_key="leases/private/secret-key",
        content_type="image/jpeg",
        size=123,
        sha256="0" * 64,
    )
    download = Mock()
    monkeypatch.setattr("apps.maintenance.views.attachment_download_url", download)
    client.force_login(maintenance_users["outsider"])

    response = client.get(download_url(attachment))

    assert response.status_code == 404
    download.assert_not_called()


def test_detail_query_is_membership_constrained_and_avoids_n_plus_one(
    client, maintenance_request, maintenance_users
):
    for index in range(5):
        MaintenanceComment.objects.create(
            request=maintenance_request,
            author=maintenance_users["tenant"],
            body=f"留言 {index}",
        )
        MaintenanceStatusEvent.objects.create(
            request=maintenance_request,
            actor=maintenance_users["landlord"],
            from_status="pending",
            to_status="accepted",
        )
        MaintenanceAttachment.objects.create(
            request=maintenance_request,
            uploaded_by=maintenance_users["tenant"],
            storage_key=f"leases/private/{index}",
            content_type="image/png",
            size=index + 1,
            sha256=f"{index:064x}",
        )
    client.force_login(maintenance_users["tenant"])

    with CaptureQueriesContext(connection) as queries:
        response = client.get(detail_url(maintenance_request))

    assert response.status_code == 200
    assert len(queries) <= 8
    request_queries = [
        query["sql"].lower()
        for query in queries
        if "maintenance_maintenancerequest" in query["sql"].lower()
    ]
    assert request_queries
    assert "leases_leasemember" in request_queries[0]
