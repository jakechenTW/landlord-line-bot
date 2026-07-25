"""HTTP endpoints owned by the LINE integration."""

import json

from django.conf import settings
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.linebot.signatures import verify_webhook_signature


@csrf_exempt
@require_POST
def webhook(request):
    raw_body = request.body
    signature = request.headers.get("X-Line-Signature", "")
    if not verify_webhook_signature(
        raw_body=raw_body,
        signature=signature,
        secret=settings.LINE_CHANNEL_SECRET,
    ):
        return HttpResponse(status=400)

    try:
        payload = json.loads(raw_body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return HttpResponse(status=400)
    if not isinstance(payload, dict) or not isinstance(payload.get("events"), list):
        return HttpResponse(status=400)
    if any(not isinstance(event, dict) for event in payload["events"]):
        return HttpResponse(status=400)
    return HttpResponse(status=200)
