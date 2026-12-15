from django.contrib import admin
from django.core.cache import cache
from django.db import connection
from django.http import HttpRequest, HttpResponse
from django.urls import path


def health(request: HttpRequest) -> HttpResponse:
    """Baza va Redis javob bersa 200 qaytaradi, aks holda 500."""
    connection.ensure_connection()
    cache.get("health")
    return HttpResponse("ok")


urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", health),
]
