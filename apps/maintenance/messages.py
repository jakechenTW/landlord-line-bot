from apps.linebot.urls import public_app_url
from apps.maintenance.models import MaintenanceRequest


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


def _maintenance_url(*, request_id):
    return public_app_url(path=f"/app/maintenance/{request_id}")


def _text(value, *, weight=None, size=None):
    item = {"type": "text", "text": str(value), "wrap": True}
    if weight is not None:
        item["weight"] = weight
    if size is not None:
        item["size"] = size
    return item


def build_maintenance_message(*, request, event_type, actor):
    try:
        event_title = EVENT_TITLES[event_type]
        status_label = STATUS_LABELS[request.status]
    except KeyError as error:
        if event_type not in EVENT_TITLES:
            raise ValueError("Unsupported maintenance event type.") from error
        raise ValueError("Unsupported maintenance status.") from error

    bubble = {
        "type": "bubble",
        "body": {
            "type": "box",
            "layout": "vertical",
            "contents": [
                _text(event_title, weight="bold", size="lg"),
                _text(f"報修：{request.title}"),
                _text(f"物件：{request.lease.property.name}"),
                _text(f"狀態：{status_label}"),
                _text(f"操作人：{actor.display_name}"),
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
                        "uri": _maintenance_url(request_id=request.id),
                    },
                    "style": "primary",
                }
            ],
        },
    }
    return {"type": "flex", "altText": event_title, "contents": bubble}
