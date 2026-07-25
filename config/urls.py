from django.urls import include, path

from apps.core.views import healthz
from apps.leases import urls as lease_urls
from apps.leases.views import dashboard, leases
from apps.linebot.views import webhook

urlpatterns = [
    path("healthz", healthz),
    path("webhooks/line", webhook, name="line-webhook"),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/leases/", include("apps.leases.urls")),
    path("app/", include("apps.maintenance.urls")),
    path("app/leases/", include(lease_urls.app_urlpatterns)),
    path("app", dashboard.dashboard, name="app-dashboard"),
    path("app/login", dashboard.liff_login, name="app-liff-login"),
    path(
        "app/invitations/accept",
        leases.accept_invitation_view,
        name="app-invitation-accept",
    ),
    path("app/leases/new", leases.create, name="app-lease-create"),
    path("app/leases/<uuid:lease_id>", leases.detail, name="app-lease-detail"),
    path(
        "app/leases/<uuid:lease_id>/invitations",
        leases.issue_invitation_view,
        name="app-lease-invitation-issue",
    ),
]
