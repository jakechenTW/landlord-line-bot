from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET

from apps.leases.models import LeaseMember


@login_required
@require_GET
def dashboard(request):
    memberships = (
        LeaseMember.objects.active()
        .filter(user=request.user)
        .select_related("lease__property")
        .order_by("role", "lease__ends_on")
    )
    landlord_memberships = []
    tenant_memberships = []
    for membership in memberships:
        if membership.role == LeaseMember.Role.LANDLORD:
            landlord_memberships.append(membership)
        else:
            tenant_memberships.append(membership)
    return render(
        request,
        "leases/dashboard.html",
        {
            "landlord_memberships": landlord_memberships,
            "tenant_memberships": tenant_memberships,
        },
    )


@ensure_csrf_cookie
def liff_login(request):
    if request.user.is_authenticated:
        return redirect("app-dashboard")
    return render(request, "leases/liff_login.html", {"liff_id": settings.LINE_LIFF_ID})
