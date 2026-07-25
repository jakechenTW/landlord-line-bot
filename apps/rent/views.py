from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from apps.leases.authorization import require_lease_role
from apps.leases.models import Lease, LeaseMember
from apps.rent.models import PaymentReport, RentPeriod
from apps.rent.services.payments import (
    change_period,
    record_offline_payment,
    report_payment,
    review_payment,
)


class ReportPaymentForm(forms.Form):
    period_id = forms.IntegerField(min_value=1)
    note = forms.CharField(max_length=2000, required=False)
    proof_file = forms.FileField(required=False)


class ReviewPaymentForm(forms.Form):
    report_id = forms.UUIDField()
    decision = forms.ChoiceField(choices=(("confirm", "Confirm"), ("return", "Return")))
    review_note = forms.CharField(max_length=2000, required=False)


class ChangePeriodForm(forms.Form):
    period_id = forms.IntegerField(min_value=1)
    due_on = forms.DateField()
    amount = forms.IntegerField(min_value=1)
    paused = forms.TypedChoiceField(
        choices=(("false", "No"), ("true", "Yes")),
        coerce=lambda value: value == "true",
    )


class OfflinePaymentForm(forms.Form):
    period_id = forms.IntegerField(min_value=1)


def _lease_and_membership(*, user, lease_id):
    lease = get_object_or_404(
        Lease.objects.select_related("property"),
        pk=lease_id,
    )
    try:
        membership = require_lease_role(
            user=user,
            lease=lease,
            roles={LeaseMember.Role.LANDLORD, LeaseMember.Role.TENANT},
        )
    except PermissionDenied as error:
        raise Http404 from error
    return lease, membership


def _period(*, lease, period_id):
    return get_object_or_404(RentPeriod, pk=period_id, lease=lease)


def _report(*, lease, report_id):
    return get_object_or_404(
        PaymentReport.objects.select_related("period"),
        pk=report_id,
        period__lease=lease,
    )


def _page_context(*, lease, membership, error=""):
    periods = list(
        RentPeriod.objects.filter(lease=lease)
        .prefetch_related("payment_reports")
        .order_by("-year", "-month")
    )
    for period in periods:
        setattr(period, "display_amount", f"{period.amount:,}")
    return {
        "lease": lease,
        "membership": membership,
        "periods": periods,
        "read_only": lease.status != Lease.Status.ACTIVE,
        "error": error,
    }


def _invalid(request, *, lease, membership, message):
    return render(
        request,
        "rent/periods.html",
        _page_context(lease=lease, membership=membership, error=message),
        status=400,
    )


@login_required
@require_http_methods(["GET", "POST"])
def periods(request, lease_id):
    lease, membership = _lease_and_membership(
        user=request.user,
        lease_id=lease_id,
    )
    if request.method == "GET":
        return render(
            request,
            "rent/periods.html",
            _page_context(lease=lease, membership=membership),
        )
    if lease.status != Lease.Status.ACTIVE:
        raise PermissionDenied("Ended leases are read-only.")

    action = request.POST.get("action")
    if membership.role == LeaseMember.Role.TENANT and action == "report":
        form = ReportPaymentForm(request.POST, request.FILES)
        if not form.is_valid():
            return _invalid(
                request,
                lease=lease,
                membership=membership,
                message="請檢查付款回報欄位。",
            )
        period = _period(lease=lease, period_id=form.cleaned_data["period_id"])

        def operation():
            return report_payment(
                period=period,
                actor=request.user,
                note=form.cleaned_data["note"],
                proof_file=form.cleaned_data["proof_file"],
            )
    elif membership.role == LeaseMember.Role.LANDLORD and action == "review":
        review_form = ReviewPaymentForm(request.POST)
        if not review_form.is_valid():
            return _invalid(
                request,
                lease=lease,
                membership=membership,
                message="請檢查審核欄位。",
            )
        report = _report(
            lease=lease,
            report_id=review_form.cleaned_data["report_id"],
        )

        def operation():
            return review_payment(
                report=report,
                actor=request.user,
                decision=review_form.cleaned_data["decision"],
                note=review_form.cleaned_data["review_note"],
            )
    elif membership.role == LeaseMember.Role.LANDLORD and action == "change":
        change_form = ChangePeriodForm(request.POST)
        if not change_form.is_valid():
            return _invalid(
                request,
                lease=lease,
                membership=membership,
                message="請檢查期別調整欄位。",
            )
        period = _period(
            lease=lease,
            period_id=change_form.cleaned_data["period_id"],
        )

        def operation():
            return change_period(
                period=period,
                actor=request.user,
                due_on=change_form.cleaned_data["due_on"],
                amount=change_form.cleaned_data["amount"],
                paused=change_form.cleaned_data["paused"],
            )
    elif membership.role == LeaseMember.Role.LANDLORD and action == "offline":
        offline_form = OfflinePaymentForm(request.POST)
        if not offline_form.is_valid():
            return _invalid(
                request,
                lease=lease,
                membership=membership,
                message="請檢查付款期別。",
            )
        period = _period(
            lease=lease,
            period_id=offline_form.cleaned_data["period_id"],
        )

        def operation():
            return record_offline_payment(
                period=period,
                actor=request.user,
            )
    else:
        raise Http404

    try:
        operation()
    except ValidationError:
        return _invalid(
            request,
            lease=lease,
            membership=membership,
            message="操作無法完成，請重新確認目前狀態。",
        )
    return redirect("app-lease-rent", lease_id=lease.id)
