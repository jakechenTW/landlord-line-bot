import json
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.http import HttpRequest, JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST

from apps.leases.models import Lease
from apps.leases.services.invitations import (
    InvitationUnavailable,
    accept_invitation,
    is_short_code_credential,
    issue_invitation,
    revoke_invitation,
)


SHORT_CODE_ATTEMPT_LIMIT = 5
SHORT_CODE_ATTEMPT_WINDOW_SECONDS = 15 * 60


def _json_body(request: HttpRequest) -> dict | None:
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _short_code_attempt_keys(request: HttpRequest) -> tuple[str, str]:
    if request.session.session_key is None:
        request.session.save()
    session_key = request.session.session_key
    ip_address = request.META.get("REMOTE_ADDR", "unknown")
    return (
        f"invitation-short-code-session:{session_key}",
        f"invitation-short-code-ip:{ip_address}",
    )


def _short_code_is_rate_limited(request: HttpRequest) -> bool:
    return any(cache.get(key, 0) >= SHORT_CODE_ATTEMPT_LIMIT for key in _short_code_attempt_keys(request))


def _record_short_code_attempt(request: HttpRequest) -> None:
    for key in _short_code_attempt_keys(request):
        if cache.add(key, 1, timeout=SHORT_CODE_ATTEMPT_WINDOW_SECONDS):
            continue
        try:
            cache.incr(key)
        except ValueError:
            cache.set(key, 1, timeout=SHORT_CODE_ATTEMPT_WINDOW_SECONDS)


@login_required
@require_POST
def issue(request: HttpRequest, lease_id) -> JsonResponse:
    payload = _json_body(request)
    ttl_seconds = payload.get("ttl_seconds") if payload else None
    if not isinstance(ttl_seconds, int) or isinstance(ttl_seconds, bool) or ttl_seconds <= 0:
        return JsonResponse({"detail": "ttl_seconds must be a positive integer."}, status=400)

    lease = get_object_or_404(Lease, id=lease_id)
    issued = issue_invitation(
        lease=lease,
        actor=request.user,
        ttl=timedelta(seconds=ttl_seconds),
    )
    return JsonResponse(
        {
            "invitation_id": str(issued.invitation_id),
            "link_token": issued.link_token,
            "short_code": issued.short_code,
            "expires_at": issued.expires_at.isoformat(),
        },
        status=201,
    )


@login_required
@require_POST
def revoke(request: HttpRequest, invitation_id) -> JsonResponse:
    try:
        revoke_invitation(invitation_id=invitation_id, actor=request.user)
    except InvitationUnavailable:
        return JsonResponse({"detail": "Invitation is unavailable."}, status=410)
    return JsonResponse({}, status=204)


@login_required
@require_POST
def accept(request: HttpRequest) -> JsonResponse:
    payload = _json_body(request)
    credential = payload.get("credential") if payload else None
    if not isinstance(credential, str) or not credential:
        return JsonResponse({"detail": "credential is required."}, status=400)

    is_short_code = is_short_code_credential(credential)
    if is_short_code and _short_code_is_rate_limited(request):
        return JsonResponse({"detail": "Too many invitation attempts."}, status=429)
    if is_short_code:
        _record_short_code_attempt(request)

    try:
        member = accept_invitation(credential=credential, user=request.user)
    except InvitationUnavailable:
        return JsonResponse({"detail": "Invitation is unavailable."}, status=410)
    return JsonResponse({"member_id": str(member.id)}, status=201)
