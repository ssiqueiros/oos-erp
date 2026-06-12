from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets

from apps.generales.api.serializers import EmpresaSerializer, SucursalSerializer
from apps.generales.models import Empresa, Sucursal
from apps.seguridad.permissions import PrivilegioPorAccion


class EmpresaViewSet(viewsets.ModelViewSet):
    """CRUD JSON para Empresa.

    Multi-empresa: los superusuarios (dueños del producto) ven y administran
    todas las empresas; un usuario normal solo ve la suya.
    """

    queryset = Empresa.objects.all()
    serializer_class = EmpresaSerializer
    permission_classes = [PrivilegioPorAccion]
    programa_clave = "GEN_EMPRESAS_LIST"
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["activo"]
    search_fields = ["clave", "razon_social", "nombre_comercial", "rfc"]
    ordering_fields = ["clave", "razon_social", "fecha_modificacion"]
    ordering = ["clave"]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if user.is_superuser:
            return qs
        return qs.filter(pk=user.empresa_id) if user.empresa_id else qs.none()


class SucursalViewSet(viewsets.ModelViewSet):
    """CRUD JSON para Sucursal.

    Multi-empresa: un usuario normal solo ve/administra sucursales de su
    propia empresa. Los superusuarios ven todas.
    """

    queryset = Sucursal.objects.select_related("empresa").all()
    serializer_class = SucursalSerializer
    permission_classes = [PrivilegioPorAccion]
    programa_clave = "GEN_SUCURSALES_LIST"
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["activo", "empresa"]
    search_fields = ["clave", "nombre", "empresa__clave", "empresa__razon_social"]
    ordering_fields = ["clave", "nombre", "fecha_modificacion"]
    ordering = ["empresa", "clave"]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if user.is_superuser:
            return qs
        return qs.filter(empresa_id=user.empresa_id) if user.empresa_id else qs.none()
