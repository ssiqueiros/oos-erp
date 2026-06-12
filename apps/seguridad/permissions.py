"""
Clases de permiso DRF basadas en privilegios OOS.

Uso desde un ViewSet:
    class EmpresaViewSet(viewsets.ModelViewSet):
        programa_clave = "GEN_EMPRESAS_LIST"
        permission_classes = [PrivilegioPorAccion]

`PrivilegioPorAccion` mapea automáticamente la acción DRF al privilegio:
    list/retrieve  -> CONS
    create         -> ALTA
    update/partial_update -> MOD
    destroy        -> DEL

Para acciones custom (`@action`), el ViewSet declara su propio mapeo:
    class UsuarioViewSet(viewsets.ModelViewSet):
        programa_clave = "SEG_USUARIOS_LIST"
        privilegio_por_accion_extra = {
            "inactivar": "DEL",
            "reactivar": "MOD",
            "reenviar_link_activacion": "MOD",
            "resetear_2fa": "MOD",
        }

El nombre de la acción es el nombre del método decorado con @action
(el guion bajo se respeta; DRF lo convierte a guion en la URL).

La responsabilidad activa se resuelve igual que en el decorador
(`request.session["responsabilidad_activa"]` con fallback al `Programa.nombre_modulo`).
"""

from __future__ import annotations

from rest_framework.permissions import BasePermission

from apps.seguridad.utils import resolver_responsabilidad_activa

ACCION_A_PRIVILEGIO = {
    "list": "CONS",
    "retrieve": "CONS",
    "create": "ALTA",
    "update": "MOD",
    "partial_update": "MOD",
    "destroy": "DEL",
}


class PrivilegioPorAccion(BasePermission):
    """Verifica que el usuario tenga el privilegio que corresponde
    a la acción DRF que está ejecutando. Requiere que el ViewSet
    declare `programa_clave = "..."` como atributo de clase.

    El ViewSet puede declarar `privilegio_por_accion_extra` (dict) para
    mapear acciones custom (`@action`) a su privilegio correspondiente.
    """

    message = "No tienes privilegio para esta acción."

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False

        programa_clave = getattr(view, "programa_clave", None)
        if not programa_clave:
            # Sin programa_clave declarado en el ViewSet: rechazar por seguridad.
            return False

        extra = getattr(view, "privilegio_por_accion_extra", None) or {}
        privilegio_clave = ACCION_A_PRIVILEGIO.get(view.action) or extra.get(view.action)
        if not privilegio_clave:
            # Acción no mapeada (ni estándar ni custom registrada): rechazar.
            return False

        responsabilidad = resolver_responsabilidad_activa(request, programa_clave)
        cache = getattr(request, "privilegios", None)
        if cache is None:
            return False
        return cache.tiene(programa_clave, privilegio_clave, responsabilidad)
