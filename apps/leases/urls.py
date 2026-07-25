from django.urls import path

from apps.leases.views import documents, invitations


urlpatterns = [
    path("<uuid:lease_id>/invitations", invitations.issue),
    path("invitations/<uuid:invitation_id>/revoke", invitations.revoke),
    path("invitations/accept", invitations.accept),
]

app_urlpatterns = [
    path(
        "<uuid:lease_id>/documents",
        documents.index,
        name="app-lease-documents",
    ),
    path(
        "<uuid:lease_id>/documents/<uuid:document_id>/download",
        documents.download,
        name="app-lease-document-download",
    ),
]
