from datetime import timedelta
from urllib.parse import urlencode

from django import forms
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.leases.authorization import require_lease_role
from apps.leases.models import Lease, LeaseMember
from apps.leases.services.invitations import issue_invitation
from apps.leases.services.leases import create_lease


class LeaseForm(forms.Form):
    property_name = forms.CharField(max_length=255)
    address = forms.CharField(max_length=500)
    starts_on = forms.DateField()
    ends_on = forms.DateField()
    monthly_rent = forms.IntegerField(min_value=1)
    deposit = forms.IntegerField(min_value=0)
    due_day = forms.IntegerField(min_value=1, max_value=28)

    def clean(self):
        cleaned_data = super().clean()
        starts_on = cleaned_data.get("starts_on")
        ends_on = cleaned_data.get("ends_on")
        if starts_on and ends_on and ends_on < starts_on:
            self.add_error("ends_on", "The lease end date cannot precede the start date.")
        return cleaned_data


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
def detail(request, lease_id):
    lease, membership = _lease_for_member(user=request.user, lease_id=lease_id)
    invitations = []
    if membership.role == LeaseMember.Role.LANDLORD:
        invitations = lease.invitations.order_by("-created_at")
    return render(
        request,
        "leases/detail.html",
        {"lease": lease, "membership": membership, "invitations": invitations},
    )


def _invite_url(request, link_token):
    base_url = settings.LIFF_APP_URL.strip() or request.build_absolute_uri(reverse("app-liff-login"))
    separator = "&" if "?" in base_url else "?"
    return f"{base_url}{separator}{urlencode({'invite': link_token})}"


@login_required
@require_POST
def issue_invitation_view(request, lease_id):
    lease, _ = _lease_for_member(user=request.user, lease_id=lease_id)
    issued = issue_invitation(lease=lease, actor=request.user, ttl=timedelta(days=1))
    return render(
        request,
        "leases/invitation_issued.html",
        {
            "lease": lease,
            "invite_url": _invite_url(request, issued.link_token),
            "short_code": issued.short_code,
            "expires_at": issued.expires_at,
        },
    )
