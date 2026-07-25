from django.core.exceptions import PermissionDenied


class LeaseReadOnly(PermissionDenied):
    """Raised when a domain mutation targets a historical lease."""
