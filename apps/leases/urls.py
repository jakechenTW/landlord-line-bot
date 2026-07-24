from django.urls import path

from apps.leases.views import invitations


urlpatterns = [
    path("<uuid:lease_id>/invitations", invitations.issue),
    path("invitations/<uuid:invitation_id>/revoke", invitations.revoke),
    path("invitations/accept", invitations.accept),
]
