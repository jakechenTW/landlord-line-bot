from django.core.exceptions import PermissionDenied, ValidationError

from apps.leases.authorization import require_lease_role
from apps.leases.models import Lease, LeaseMember
from apps.maintenance.models import MaintenanceRequest


LEASE_PARTY_ROLES = {
    LeaseMember.Role.LANDLORD,
    LeaseMember.Role.TENANT,
}


def locked_persisted_request(request):
    return (
        MaintenanceRequest.objects.select_for_update()
        .select_related("lease")
        .get(pk=request.pk)
    )


def persisted_request(request):
    return MaintenanceRequest.objects.select_related("lease").get(pk=request.pk)


def require_current_request_member(*, request, actor):
    membership = require_lease_role(
        user=actor,
        lease=request.lease,
        roles=LEASE_PARTY_ROLES,
    )
    if not membership.user.is_active:
        raise PermissionDenied("Inactive users cannot access maintenance history.")
    return membership


def require_mutable_request(request):
    if request.lease.status != Lease.Status.ACTIVE:
        raise ValidationError("Maintenance changes require an active lease.")
