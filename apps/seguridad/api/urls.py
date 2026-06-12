from rest_framework.routers import DefaultRouter

from apps.seguridad.api.viewsets import (
    AccesosUsuarioViewSet,
    BitacoraAccesoViewSet,
    BitacoraAccionViewSet,
    DashboardSeguridadViewSet,
    MenuProgramaViewSet,
    MenuViewSet,
    ParametroViewSet,
    PrivilegioViewSet,
    ProgramaViewSet,
    ResponsabilidadUsuarioViewSet,
    ResponsabilidadViewSet,
)

router = DefaultRouter()
router.register(r"parametros", ParametroViewSet, basename="parametro")
router.register(r"privilegios", PrivilegioViewSet, basename="privilegio")
router.register(r"programas", ProgramaViewSet, basename="programa")
router.register(r"responsabilidades", ResponsabilidadViewSet, basename="responsabilidad")
router.register(r"menus", MenuViewSet, basename="menu")
router.register(r"menu-programas", MenuProgramaViewSet, basename="menuprograma")
router.register(
    r"responsabilidad-usuarios",
    ResponsabilidadUsuarioViewSet,
    basename="responsabilidad-usuario",
)
router.register(r"accesos-usuario", AccesosUsuarioViewSet, basename="accesos-usuario")
router.register(r"bitacora-acceso", BitacoraAccesoViewSet, basename="bitacora-acceso")
router.register(r"bitacora-accion", BitacoraAccionViewSet, basename="bitacora-accion")
router.register(r"dashboard-seguridad", DashboardSeguridadViewSet, basename="dashboard-seguridad")

urlpatterns = router.urls
