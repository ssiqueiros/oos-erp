from rest_framework.routers import DefaultRouter

from apps.accounts.api.viewsets import TipoUsuarioViewSet, UsuarioViewSet

router = DefaultRouter()
router.register(r"tipos-usuario", TipoUsuarioViewSet, basename="tipo-usuario")
router.register(r"usuarios", UsuarioViewSet, basename="usuario")

urlpatterns = router.urls
