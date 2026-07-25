from django.conf import settings
from django.contrib.auth import login
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from apps.accounts.models import User


@csrf_exempt
@require_http_methods(["GET", "POST"])
def identity(request):
    if not settings.TEST_IDENTITY_ENABLED:
        raise Http404
    if request.method == "GET":
        return render(request, "test_identity.html")

    user = get_object_or_404(
        User,
        line_subject=request.POST.get("line_subject", ""),
        is_active=True,
    )
    login(request, user)
    return redirect("app-dashboard")
