from django.urls import path

from config.test_identity import identity
from config.urls import urlpatterns as application_urlpatterns


urlpatterns = [
    *application_urlpatterns,
    path("__test__/identity", identity, name="test-identity"),
]
