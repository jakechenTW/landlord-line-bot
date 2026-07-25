from django.urls import path

from apps.maintenance import views


urlpatterns = [
    path(
        "leases/<uuid:lease_id>/maintenance",
        views.request_list,
        name="app-maintenance-list",
    ),
    path(
        "leases/<uuid:lease_id>/maintenance/new",
        views.request_create,
        name="app-maintenance-create",
    ),
    path(
        "maintenance/<uuid:request_id>",
        views.request_detail,
        name="app-maintenance-detail",
    ),
    path(
        (
            "maintenance/<uuid:request_id>/attachments/"
            "<uuid:attachment_id>/download"
        ),
        views.attachment_download,
        name="app-maintenance-attachment-download",
    ),
]
