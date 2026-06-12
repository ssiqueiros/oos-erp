from rest_framework.routers import DefaultRouter

from apps.generales.api.viewsets import EmpresaViewSet, SucursalViewSet

router = DefaultRouter()
router.register(r"empresas", EmpresaViewSet, basename="empresa")
router.register(r"sucursales", SucursalViewSet, basename="sucursal")

urlpatterns = router.urls
