from urllib.parse import urlsplit

from django.conf import settings


EVENT_LABELS = {
    "rent.due": ("租金提醒", "待繳"),
    "rent.overdue": ("租金逾期提醒", "逾期"),
    "payment.reported": ("付款已回報", "待房東確認"),
    "payment.confirmed": ("付款已確認", "已繳"),
    "payment.returned": ("付款回報已退回", "待重新處理"),
    "payment.offline_recorded": ("付款已登記", "已繳"),
}


def _rent_url(*, lease_id):
    base_url = settings.PUBLIC_BASE_URL.strip().rstrip("/")
    parsed = urlsplit(base_url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("PUBLIC_BASE_URL must be an absolute HTTPS URL.")
    return f"{base_url}/app/leases/{lease_id}/rent"


def _text(value, *, weight=None, size=None):
    item = {"type": "text", "text": str(value), "wrap": True}
    if weight is not None:
        item["weight"] = weight
    if size is not None:
        item["size"] = size
    return item


def _bubble(*, title, lines, lease_id):
    return {
        "type": "bubble",
        "body": {
            "type": "box",
            "layout": "vertical",
            "contents": [
                _text(title, weight="bold", size="lg"),
                *[_text(line) for line in lines],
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
                        "label": "查看租金",
                        "uri": _rent_url(lease_id=lease_id),
                    },
                    "style": "primary",
                }
            ],
        },
    }


def build_rent_message(*, event_type, period=None, report=None):
    try:
        title, status = EVENT_LABELS[event_type]
    except KeyError as error:
        raise ValueError("Unsupported rent event type.") from error
    if report is not None:
        period = report.period
    if period is None:
        raise ValueError("A rent period or payment report is required.")
    lease = period.lease
    bubble = _bubble(
        title=title,
        lines=[
            f"物件：{lease.property.name}",
            f"期別：{period.year:04d}-{period.month:02d}",
            f"金額：NT$ {period.amount:,}",
            f"狀態：{status}",
        ],
        lease_id=lease.id,
    )
    return {"type": "flex", "altText": title, "contents": bubble}


def build_lease_expiry_message(*, lease, days_remaining):
    title = "租約到期提醒"
    bubble = _bubble(
        title=title,
        lines=[
            f"物件：{lease.property.name}",
            f"租約到期日：{lease.ends_on.isoformat()}",
            f"剩餘天數：{days_remaining}",
            "狀態：即將到期",
        ],
        lease_id=lease.id,
    )
    return {"type": "flex", "altText": title, "contents": bubble}
