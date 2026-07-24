from django.db import transaction

from apps.audit.services import record_event
from apps.leases.models import Lease, LeaseMember, Property


@transaction.atomic
def create_lease(
    *,
    landlord,
    property_name,
    address,
    starts_on,
    ends_on,
    monthly_rent,
    deposit,
    due_day,
):
    lease = Lease(
        starts_on=starts_on,
        ends_on=ends_on,
        monthly_rent=monthly_rent,
        deposit=deposit,
        due_day=due_day,
    )
    lease.full_clean(exclude={"property"})

    property_ = Property.objects.create(owner=landlord, name=property_name, address=address)
    lease.property = property_
    lease.save()
    LeaseMember.objects.create(lease=lease, user=landlord, role=LeaseMember.Role.LANDLORD)
    record_event(actor=landlord, action="lease.created", target=lease, after={"status": lease.status})
    return lease
