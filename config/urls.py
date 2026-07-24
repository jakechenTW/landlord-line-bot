from django.urls import include, path

from apps.core.views import healthz

urlpatterns = [
    path("healthz", healthz),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/leases/", include("apps.leases.urls")),
]
