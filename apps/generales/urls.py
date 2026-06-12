from django.urls import path

from apps.generales import views

app_name = "generales"

urlpatterns = [
    # CRUD estándar — alta/edición viven en el slide panel del listado
    path("empresas/", views.empresas_list, name="empresas_list"),
    path("sucursales/", views.sucursales_list, name="sucursales_list"),
]
