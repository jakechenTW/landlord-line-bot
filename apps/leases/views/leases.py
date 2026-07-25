from datetime import timedelta
from urllib.parse import urlencode, urlsplit, urlunsplit

from django import forms
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import (
    require_GET,
    require_http_methods,
    require_POST,
)

from apps.leases.authorization import require_lease_role
from apps.leases.models import Lease, LeaseMember
from apps.leases.services.invitations import (
    InvitationUnavailable,
    accept_invitation,
    issue_invitation,
)
from apps.leases.services.leases import create_lease
from apps.leases.views.invitations import short_code_attempt_allowed


class LeaseForm(forms.Form):
    property_name = forms.CharField(max_length=255)
    address = forms.CharField(max_length=500)
    starts_on = forms.DateField()
    ends_on = forms.DateField()
    monthly_rent = forms.IntegerField(min_value=1)
    deposit = forms.IntegerField(min_value=0)
    due_day = forms.IntegerField(min_value=1, max_value=28)

    def clean(self):
        cleaned_data = super().clean() or {}
        starts_on = cleaned_data.get("starts_on")
        ends_on = cleaned_data.get("ends_on")
        if starts_on and ends_on and ends_on < starts_on:
            self.add_error("ends_on", "The lease end date cannot precede the start date.")
        return cleaned_data


class InvitationAcceptForm(forms.Form):
    credential = forms.CharField(max_length=128)


def _lease_for_member(*, user, lease_id):
    lease = get_object_or_404(Lease.objects.select_related("property"), id=lease_id)
    try:
        member = require_lease_role(
            user=user,
            lease=lease,
            roles={LeaseMember.Role.LANDLORD, LeaseMember.Role.TENANT},
        )
    except PermissionDenied as error:
        raise Http404 from error
    return lease, member


@login_required
@require_http_methods(["GET", "POST"])
def create(request):
    form = LeaseForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            lease = create_lease(landlord=request.user, **form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, error)
        else:
            return redirect("app-lease-detail", lease_id=lease.id)
    return render(request, "leases/create.html", {"form": form})


@login_required
@require_GET
def detail(request, lease_id):
    lease, membership = _lease_for_member(user=request.user, lease_id=lease_id)
    invitations = []
    if membership.role == LeaseMember.Role.LANDLORD:
        invitations = lease.invitations.order_by("-created_at")
    return render(
        request,
        "leases/detail.html",
        {
            "lease": lease,
            "membership": membership,
            "invitations": invitations,
            "now": timezone.now(),
        },
    )


def _invite_url(request, link_token):
    base_url = settings.LIFF_APP_URL.strip() or request.build_absolute_uri(reverse("app-liff-login"))
    parsed = urlsplit(base_url)
    clean_base_url = urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))
    return f"{clean_base_url}#{urlencode({'invite': link_token})}"


@login_required
@require_POST
def issue_invitation_view(request, lease_id):
    lease, _ = _lease_for_member(user=request.user, lease_id=lease_id)
    issued = issue_invitation(lease=lease, actor=request.user, ttl=timedelta(days=1))
    response = render(
        request,
        "leases/invitation_issued.html",
        {
            "lease": lease,
            "invite_url": _invite_url(request, issued.link_token),
            "short_code": issued.short_code,
            "expires_at": issued.expires_at,
        },
    )
    response["Cache-Control"] = "no-store"
    return response


@login_required
@require_http_methods(["GET", "POST"])
def accept_invitation_view(request):
    form = InvitationAcceptForm(request.POST or None)
    if request.method == "GET":
        return render(
            request,
            "leases/invitation_accept.html",
            {"form": form, "error": ""},
        )
    if not form.is_valid():
        return render(
            request,
            "leases/invitation_accept.html",
            {"form": form, "error": "請輸入邀請碼。"},
            status=400,
        )
    if not short_code_attempt_allowed(request, form.cleaned_data["credential"]):
        return render(
            request,
            "leases/invitation_accept.html",
            {
                "form": InvitationAcceptForm(),
                "error": "邀請碼無效或已失效。",
            },
            status=429,
        )
    try:
        membership = accept_invitation(
            credential=form.cleaned_data["credential"],
            user=request.user,
        )
    except InvitationUnavailable:
        return render(
            request,
            "leases/invitation_accept.html",
            {"form": form, "error": "邀請碼無效或已失效。"},
            status=410,
        )
    return redirect("app-lease-detail", lease_id=membership.lease_id)
