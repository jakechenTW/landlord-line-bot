import pytest
from django.contrib.admin.sites import AdminSite
from django.test import RequestFactory

from apps.audit.admin import AuditEventAdmin
from apps.audit.models import AuditEvent


@pytest.mark.django_db
def test_audit_admin_is_strictly_read_only(django_user_model):
    staff = django_user_model.objects.create_superuser(
        line_subject="audit-admin",
    )
    request = RequestFactory().get("/admin/audit/auditevent/")
    request.user = staff
    model_admin = AuditEventAdmin(AuditEvent, AdminSite())

    assert model_admin.has_view_permission(request) is True
    assert model_admin.has_add_permission(request) is False
    assert model_admin.has_change_permission(request) is False
    assert model_admin.has_change_permission(request, AuditEvent()) is False
    assert model_admin.has_delete_permission(request) is False
    assert model_admin.has_delete_permission(request, AuditEvent()) is False
    assert set(model_admin.get_readonly_fields(request)) == {
        field.name for field in AuditEvent._meta.fields
    }
    assert "delete_selected" not in model_admin.get_actions(request)
