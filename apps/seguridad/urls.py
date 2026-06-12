from django.urls import URLPattern, URLResolver, path

from apps.seguridad import views

app_name = "seguridad"

urlpatterns: list[URLPattern | URLResolver] = [
    # Dashboard del módulo Seguridad (épica 1.24)
    path("dashboard/", views.dashboard_seguridad, name="dashboard_seguridad"),
    # Parámetros del sistema (CRUD estándar — épica 1.36)
    path("parametros/", views.parametros_list, name="parametros_list"),
    # Privilegios (CRUD estándar — épica 1.28)
    path("privilegios/", views.privilegios_list, name="privilegios_list"),
    # Programas / Subprogramas / Funciones (épica 1.27)
    path("programas/", views.programa_list, name="programa_list"),
    # Centro de comando de Responsabilidades — Vista A (épica 1.9)
    path("responsabilidades/", views.responsabilidades_list, name="responsabilidades_list"),
    # Centro de comando de Responsabilidades — Vista B (matriz de privilegios, épica 1.9)
    path(
        "responsabilidades/<int:resp_id>/",
        views.responsabilidad_centro_comando,
        name="responsabilidad_centro_comando",
    ),
    # Centro de comando de Responsabilidades — Vista C (editor de menús, épica 1.9)
    path(
        "responsabilidades/<int:resp_id>/menus/",
        views.responsabilidad_menus,
        name="responsabilidad_menus",
    ),
    # Reporte consolidado de accesos por usuario (épica 1.42)
    path("accesos-usuario/", views.accesos_usuario_list, name="accesos_usuario_list"),
    # Viewer Bitácora de Acceso (épica 1.38)
    path("bitacora-acceso/", views.bitacora_acceso_list, name="bitacora_acceso_list"),
    # Viewer Bitácora de Acción (épica 1.39)
    path("bitacora-accion/", views.bitacora_accion_list, name="bitacora_accion_list"),
]
