from django.urls import path, re_path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.home, name="home"),
    # Catch-all para pantallas placeholder de módulos no implementados.
    # Acepta rutas como /m/seguridad/usuarios/, /m/inventarios/almacenes/, etc.
    re_path(r"^m/(?P<route>[a-z]+/[a-z]+)/?$", views.placeholder, name="placeholder"),
    re_path(r"^m/(?P<route>[a-z]+)/?$", views.placeholder, name="placeholder_single"),
]
