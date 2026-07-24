from django.core.exceptions import PermissionDenied

from apps.leases.models import LeaseMember


def require_lease_role(*, user, lease, roles):
    try:
        return LeaseMember.objects.active().get(lease=lease, user=user, role__in=roles)
    except LeaseMember.DoesNotExist as error:
        raise PermissionDenied("You do not have the required lease role.") from error
