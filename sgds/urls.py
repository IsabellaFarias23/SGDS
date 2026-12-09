from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView
from rest_framework.authtoken.views import obtain_auth_token

urlpatterns = [
    path("", RedirectView.as_view(url="/api/v1/", permanent=False)),
    path("admin/", admin.site.urls),
    path("api/v1/auth/login/", obtain_auth_token, name="api-login"),
    path("api/v1/", include("doacoes.urls")),
    path("api-auth/", include("rest_framework.urls")),
]