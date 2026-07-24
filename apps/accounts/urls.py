from django.urls import path

from apps.accounts.views import line_login

urlpatterns = [path("line", line_login)]
