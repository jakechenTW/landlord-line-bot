import json
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST

from apps.leases.models import Lease
from apps.leases.services.invitations import (
    InvitationUnavailable,
    accept_invitation,
    consume_short_code_attempt,
    is_short_code_credential,
    issue_invitation,
    revoke_invitation,
)


def _json_body(request: HttpRequest) -> dict | None:
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _short_code_attempt_identifiers(request: HttpRequest) -> tuple[str, str]:
    if request.session.session_key is None:
        request.session.save()
    session_key = request.session.session_key
    if session_key is None:
        raise RuntimeError("Session key was not created.")
    ip_address = request.META.get("REMOTE_ADDR", "unknown")
    return session_key, ip_address


def short_code_attempt_allowed(request: HttpRequest, credential: str) -> bool:
    if not is_short_code_credential(credential):
        return True

    session_key, ip_address = _short_code_attempt_identifiers(request)
    return consume_short_code_attempt(session_key=session_key, ip_address=ip_address)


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

    if not short_code_attempt_allowed(request, credential):
        return JsonResponse({"detail": "Invitation is unavailable."}, status=429)

    try:
        member = accept_invitation(credential=credential, user=request.user)
    except InvitationUnavailable:
        return JsonResponse({"detail": "Invitation is unavailable."}, status=410)
    return JsonResponse({"member_id": str(member.id)}, status=201)
