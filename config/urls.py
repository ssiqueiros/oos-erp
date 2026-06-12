from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import URLPattern, URLResolver, path

urlpatterns: list[URLPattern | URLResolver] = [
    path("admin/", admin.site.urls),
    # Las rutas de cada módulo se agregan conforme se migran:
    # path("", include("apps.dashboard.urls")),
    # path("usuarios/", include("apps.accounts.urls")),
    # path("seguridad/", include("apps.seguridad.urls")),
    # path("generales/", include("apps.generales.urls")),
    # path("soporte/", include("apps.soporte.urls")),
    # API DRF
    # path("api/seguridad/", include("apps.seguridad.api.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
