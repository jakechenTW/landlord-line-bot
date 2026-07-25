from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.leases.models import Lease, LeaseMember, Property
from apps.notifications.models import NotificationDelivery
from apps.rent.models import PaymentReport, RentPeriod, RentSchedule
from apps.rent.services.payments import report_payment


@pytest.fixture
def rent_page_setup(django_user_model):
    landlord = django_user_model.objects.create_user(line_subject="page-landlord")
    tenant = django_user_model.objects.create_user(line_subject="page-tenant")
    outsider = django_user_model.objects.create_user(line_subject="page-outsider")
    property_ = Property.objects.create(
        owner=landlord, name="信義租屋", address="台北市信義區"
    )
    lease = Lease.objects.create(
        property=property_,
        starts_on=date(2026, 1, 1),
        ends_on=date(2026, 12, 31),
        monthly_rent=21_000,
        deposit=42_000,
        due_day=5,
    )
    landlord_member = LeaseMember.objects.create(
        lease=lease, user=landlord, role=LeaseMember.Role.LANDLORD
    )
    tenant_member = LeaseMember.objects.create(
        lease=lease, user=tenant, role=LeaseMember.Role.TENANT
    )
    schedule = RentSchedule.objects.create(
        lease=lease, amount=21_000, due_day=5
    )
    period = RentPeriod.objects.create(
        lease=lease,
        year=2026,
        month=7,
        due_on=date(2026, 7, 5),
        amount=21_000,
    )
    return {
        "lease": lease,
        "period": period,
        "schedule": schedule,
        "landlord": landlord,
        "tenant": tenant,
        "outsider": outsider,
        "landlord_member": landlord_member,
        "tenant_member": tenant_member,
    }


def _url(setup):
    return reverse("app-lease-rent", args=[setup["lease"].id])


@pytest.mark.django_db
def test_rent_page_requires_login(client, rent_page_setup):
    response = client.get(_url(rent_page_setup))

    assert response.status_code == 302


@pytest.mark.django_db
@pytest.mark.parametrize(("role", "shown", "hidden"), [
    ("tenant", 'value="report"', 'value="offline"'),
    ("landlord", 'value="offline"', 'value="report"'),
])
def test_rent_page_renders_only_role_actions(
    client, rent_page_setup, role, shown, hidden
):
    client.force_login(rent_page_setup[role])

    response = client.get(_url(rent_page_setup))

    assert response.status_code == 200
    content = response.content.decode()
    assert shown in content
    assert hidden not in content
    assert "信義租屋" in content
    assert "21,000" in content


@pytest.mark.django_db
def test_removed_member_and_outsider_get_non_enumerating_404(client, rent_page_setup):
    rent_page_setup["tenant_member"].removed_at = timezone.now()
    rent_page_setup["tenant_member"].save(update_fields=["removed_at"])

    for user in (rent_page_setup["tenant"], rent_page_setup["outsider"]):
        client.force_login(user)
        assert client.get(_url(rent_page_setup)).status_code == 404


@pytest.mark.django_db
def test_ended_lease_is_read_only(client, rent_page_setup):
    rent_page_setup["lease"].status = Lease.Status.ENDED
    rent_page_setup["lease"].save(update_fields=["status"])
    client.force_login(rent_page_setup["landlord"])

    response = client.get(_url(rent_page_setup))

    assert response.status_code == 200
    assert 'method="post"' not in response.content.decode().lower()
    post = client.post(
        _url(rent_page_setup),
        {"action": "offline", "period_id": rent_page_setup["period"].id},
    )
    assert post.status_code == 403


@pytest.mark.django_db
def test_tenant_reports_payment_with_prg(client, rent_page_setup):
    client.force_login(rent_page_setup["tenant"])

    response = client.post(
        _url(rent_page_setup),
        {
            "action": "report",
            "period_id": rent_page_setup["period"].id,
            "note": "已轉帳",
        },
    )

    assert response.status_code == 302
    assert response.url == _url(rent_page_setup)
    rent_page_setup["period"].refresh_from_db()
    assert rent_page_setup["period"].status == RentPeriod.Status.PENDING_CONFIRMATION
    assert PaymentReport.objects.get().note == "已轉帳"


@pytest.mark.django_db
def test_tenant_proof_is_passed_to_payment_service(
    client, rent_page_setup, monkeypatch
):
    client.force_login(rent_page_setup["tenant"])
    proof = SimpleUploadedFile("proof.png", b"\x89PNG\r\n", content_type="image/png")
    calls = []

    def report(**kwargs):
        calls.append(kwargs)
        return object()

    monkeypatch.setattr("apps.rent.views.report_payment", report)

    response = client.post(
        _url(rent_page_setup),
        {
            "action": "report",
            "period_id": rent_page_setup["period"].id,
            "note": "附件",
            "proof_file": proof,
        },
    )

    assert response.status_code == 302
    assert calls[0]["proof_file"].name == "proof.png"


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("decision", "expected_period", "expected_report"),
    [
        ("confirm", RentPeriod.Status.PAID, PaymentReport.Status.CONFIRMED),
        ("return", RentPeriod.Status.WAITING, PaymentReport.Status.RETURNED),
    ],
)
def test_landlord_reviews_payment_with_prg(
    client, rent_page_setup, decision, expected_period, expected_report
):
    report = report_payment(
        period=rent_page_setup["period"],
        actor=rent_page_setup["tenant"],
        note="請確認",
    )
    client.force_login(rent_page_setup["landlord"])

    response = client.post(
        _url(rent_page_setup),
        {
            "action": "review",
            "report_id": report.id,
            "decision": decision,
            "review_note": "已處理",
        },
    )

    assert response.status_code == 302
    report.refresh_from_db()
    rent_page_setup["period"].refresh_from_db()
    assert report.status == expected_report
    assert rent_page_setup["period"].status == expected_period


@pytest.mark.django_db
def test_landlord_changes_only_single_period(client, rent_page_setup):
    client.force_login(rent_page_setup["landlord"])

    response = client.post(
        _url(rent_page_setup),
        {
            "action": "change",
            "period_id": rent_page_setup["period"].id,
            "due_on": "2026-07-12",
            "amount": "22000",
            "paused": "true",
        },
    )

    assert response.status_code == 302
    rent_page_setup["period"].refresh_from_db()
    rent_page_setup["schedule"].refresh_from_db()
    assert rent_page_setup["period"].due_on == date(2026, 7, 12)
    assert rent_page_setup["period"].amount == 22_000
    assert rent_page_setup["period"].reminders_paused is True
    assert rent_page_setup["schedule"].amount == 21_000
    assert rent_page_setup["schedule"].due_day == 5


@pytest.mark.django_db
def test_landlord_records_offline_payment_with_audit_and_notification(
    client, rent_page_setup
):
    client.force_login(rent_page_setup["landlord"])

    response = client.post(
        _url(rent_page_setup),
        {"action": "offline", "period_id": rent_page_setup["period"].id},
    )

    assert response.status_code == 302
    rent_page_setup["period"].refresh_from_db()
    assert rent_page_setup["period"].status == RentPeriod.Status.PAID
    assert PaymentReport.objects.count() == 0
    assert AuditEvent.objects.filter(action="payment.offline_recorded").count() == 1
    delivery = NotificationDelivery.objects.get(
        event_type="payment.offline_recorded"
    )
    assert delivery.recipient == rent_page_setup["tenant"]


@pytest.mark.django_db
def test_post_rejects_cross_lease_period_without_mutation(
    client, rent_page_setup, django_user_model
):
    other_owner = django_user_model.objects.create_user(line_subject="other-owner")
    other_property = Property.objects.create(
        owner=other_owner, name="他人租約", address="新北市"
    )
    other_lease = Lease.objects.create(
        property=other_property,
        starts_on=date(2026, 1, 1),
        ends_on=date(2026, 12, 31),
        monthly_rent=10_000,
        deposit=20_000,
        due_day=5,
    )
    other_period = RentPeriod.objects.create(
        lease=other_lease,
        year=2026,
        month=7,
        due_on=date(2026, 7, 5),
        amount=10_000,
    )
    client.force_login(rent_page_setup["landlord"])

    response = client.post(
        _url(rent_page_setup),
        {"action": "offline", "period_id": other_period.id},
    )

    assert response.status_code == 404
    other_period.refresh_from_db()
    assert other_period.status == RentPeriod.Status.WAITING


@pytest.mark.django_db
def test_wrong_role_and_invalid_form_are_safe(client, rent_page_setup):
    client.force_login(rent_page_setup["tenant"])
    wrong_role = client.post(
        _url(rent_page_setup),
        {"action": "offline", "period_id": rent_page_setup["period"].id},
    )
    invalid = client.post(
        _url(rent_page_setup),
        {"action": "report", "period_id": "not-an-id", "note": "x"},
    )

    assert wrong_role.status_code == 404
    assert invalid.status_code == 400
    assert "Traceback" not in invalid.content.decode()


@pytest.mark.django_db
def test_rent_post_is_csrf_protected(rent_page_setup):
    from django.test import Client

    csrf_client = Client(enforce_csrf_checks=True)
    csrf_client.force_login(rent_page_setup["tenant"])

    response = csrf_client.post(
        _url(rent_page_setup),
        {
            "action": "report",
            "period_id": rent_page_setup["period"].id,
            "note": "已轉帳",
        },
    )

    assert response.status_code == 403
