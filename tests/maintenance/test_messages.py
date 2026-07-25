import pytest

from apps.maintenance.messages import build_maintenance_message
from apps.maintenance.models import MaintenanceAttachment, MaintenanceRequest


EVENT_TITLES = {
    "maintenance.created": "報修已建立",
    "maintenance.comment.added": "報修有新留言",
    "maintenance.status_changed": "報修狀態已更新",
    "maintenance.reopened": "報修已重新開啟",
}

STATUS_LABELS = {
    MaintenanceRequest.Status.PENDING: "待處理",
    MaintenanceRequest.Status.ACCEPTED: "已受理",
    MaintenanceRequest.Status.IN_PROGRESS: "處理中",
    MaintenanceRequest.Status.COMPLETED: "已完成",
    MaintenanceRequest.Status.CLOSED: "已結案",
}


@pytest.mark.django_db
@pytest.mark.parametrize(("event_type", "event_title"), EVENT_TITLES.items())
def test_maintenance_event_message_has_safe_deterministic_flex_content(
    maintenance_request,
    settings,
    event_type,
    event_title,
):
    settings.PUBLIC_BASE_URL = "https://rent.example.test/"
    actor = maintenance_request.created_by
    actor.display_name = "王小明"
    actor.save(update_fields=["display_name"])
    maintenance_request.title = "廚房漏水"
    maintenance_request.description = (
        "不可外洩的報修描述 https://private.example.test/signed-image"
    )
    maintenance_request.contact_window = "不可外洩的聯絡時段"
    maintenance_request.save(
        update_fields=["title", "description", "contact_window", "updated_at"]
    )
    MaintenanceAttachment.objects.create(
        request=maintenance_request,
        uploaded_by=actor,
        storage_key="maintenance/private-storage-key.jpg",
        content_type="image/jpeg",
        size=123,
        sha256="a" * 64,
    )

    message = build_maintenance_message(
        request=maintenance_request,
        event_type=event_type,
        actor=actor,
    )

    assert message == {
        "type": "flex",
        "altText": event_title,
        "contents": {
            "type": "bubble",
            "body": {
                "type": "box",
                "layout": "vertical",
                "contents": [
                    {
                        "type": "text",
                        "text": event_title,
                        "wrap": True,
                        "weight": "bold",
                        "size": "lg",
                    },
                    {
                        "type": "text",
                        "text": "報修：廚房漏水",
                        "wrap": True,
                    },
                    {
                        "type": "text",
                        "text": "物件：維修附件測試宅",
                        "wrap": True,
                    },
                    {
                        "type": "text",
                        "text": "狀態：待處理",
                        "wrap": True,
                    },
                    {
                        "type": "text",
                        "text": "操作人：王小明",
                        "wrap": True,
                    },
                ],
            },
            "footer": {
                "type": "box",
                "layout": "vertical",
                "contents": [
                    {
                        "type": "button",
                        "action": {
                            "type": "uri",
                            "label": "查看報修",
                            "uri": (
                                "https://rent.example.test/app/maintenance/"
                                f"{maintenance_request.id}"
                            ),
                        },
                        "style": "primary",
                    }
                ],
            },
        },
    }
    rendered = str(message)
    assert "不可外洩的報修描述" not in rendered
    assert "不可外洩的聯絡時段" not in rendered
    assert "private.example.test" not in rendered
    assert "private-storage-key.jpg" not in rendered


@pytest.mark.django_db
@pytest.mark.parametrize(("status", "label"), STATUS_LABELS.items())
def test_maintenance_message_renders_every_status_in_traditional_chinese(
    maintenance_request,
    settings,
    status,
    label,
):
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    maintenance_request.status = status

    message = build_maintenance_message(
        request=maintenance_request,
        event_type="maintenance.status_changed",
        actor=maintenance_request.created_by,
    )

    assert message["contents"]["body"]["contents"][3]["text"] == f"狀態：{label}"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "public_base_url",
    [
        "http://rent.example.test",
        "rent.example.test",
        "https:///missing-host",
        "https://user@",
        "https://user:password@rent.example.test",
        "https://rent.example.test?tenant=one",
        "https://rent.example.test#maintenance",
        "https://rent.example.test:not-a-port",
        "https://rent.example.test:70000",
        "",
    ],
)
def test_maintenance_message_rejects_non_https_public_base_url(
    maintenance_request,
    settings,
    public_base_url,
):
    settings.PUBLIC_BASE_URL = public_base_url

    with pytest.raises(ValueError, match="absolute HTTPS URL"):
        build_maintenance_message(
            request=maintenance_request,
            event_type="maintenance.created",
            actor=maintenance_request.created_by,
        )


@pytest.mark.django_db
def test_maintenance_message_preserves_valid_public_base_path(
    maintenance_request,
    settings,
):
    settings.PUBLIC_BASE_URL = "https://rent.example.test/tenant-one/"

    message = build_maintenance_message(
        request=maintenance_request,
        event_type="maintenance.created",
        actor=maintenance_request.created_by,
    )

    action = message["contents"]["footer"]["contents"][0]["action"]
    assert action["uri"] == (
        "https://rent.example.test/tenant-one/app/maintenance/"
        f"{maintenance_request.id}"
    )


@pytest.mark.django_db
def test_maintenance_message_rejects_unsupported_event(maintenance_request):
    with pytest.raises(ValueError, match="Unsupported maintenance event type"):
        build_maintenance_message(
            request=maintenance_request,
            event_type="maintenance.attachment.added",
            actor=maintenance_request.created_by,
        )
