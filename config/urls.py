from django.conf import settings
from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.core.cache import cache
from django.db import connection
from django.http import HttpRequest, HttpResponse
from django.urls import path
from django.views.static import serve


def health(request: HttpRequest) -> HttpResponse:
    """Baza va Redis javob bersa 200 qaytaradi, aks holda 500."""
    connection.ensure_connection()
    cache.get("health")
    return HttpResponse("ok")


@staff_member_required
def media(request: HttpRequest, path: str) -> HttpResponse:
    """Yuklangan rasmlarni faqat admin panelga kira oladigan xodimga ko'rsatadi."""
    return serve(request, path, document_root=settings.MEDIA_ROOT)


urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", health),
    path("media/<path:path>", media),
]
