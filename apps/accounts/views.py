import json

from django.contrib.auth import login
from django.http import HttpRequest, JsonResponse
from django.views.decorators.http import require_POST

from apps.accounts.models import User
from apps.accounts.services.line_identity import InvalidLineToken, verify_line_id_token
from apps.accounts.services.rich_menu_assignment import schedule_rich_menu_assignment


@require_POST
def line_login(request: HttpRequest) -> JsonResponse:
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"detail": "Invalid JSON body."}, status=400)

    id_token = payload.get("id_token") if isinstance(payload, dict) else None
    if not isinstance(id_token, str) or not (id_token := id_token.strip()):
        return JsonResponse({"detail": "id_token is required."}, status=400)

    try:
        identity = verify_line_id_token(id_token)
    except InvalidLineToken:
        return JsonResponse({"detail": "Invalid LINE token."}, status=401)

    user, created = User.objects.update_or_create(
        line_subject=identity.subject,
        defaults={
            "display_name": identity.display_name,
            "picture_url": identity.picture_url,
        },
    )
    if created:
        user.set_unusable_password()
        user.save(update_fields=["password"])

    if not user.is_active:
        return JsonResponse({"detail": "Account access is unavailable."}, status=403)

    login(request, user)
    schedule_rich_menu_assignment(user=user)
    return JsonResponse({"user_id": str(user.id)})
