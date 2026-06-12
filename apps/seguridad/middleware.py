"""
Middleware de seguridad OOS Sistemas.

Cachea los privilegios del usuario una sola vez por request.
Sin esto, una pantalla con N verificaciones de privilegio dispararía N queries.
"""

from __future__ import annotations

from apps.seguridad.models import Privilegio, ResponsabilidadUsuarioPrivilegio


class PrivilegiosUsuario:
    """Cache lazy de privilegios del usuario activo.

    Carga UNA query con todos los (programa_clave, privilegio_clave, responsabilidad_nombre)
    del usuario y los guarda en un set. Las verificaciones posteriores son O(1) en memoria.
    """

    def __init__(self, usuario):
        self.usuario = usuario
        self._cargado = False
        # Set de tuplas (programa_clave, privilegio_clave, responsabilidad_nombre)
        self._tuplas: set[tuple[str, str, str]] = set()
        self._claves_super: set[str] | None = None

    def _cargar(self) -> None:
        if self._cargado:
            return
        self._cargado = True
        if not self.usuario or not self.usuario.is_authenticated:
            return
        if self.usuario.is_superuser:
            # Para superuser cacheamos las claves de todos los privilegios activos del sistema.
            self._claves_super = set(
                Privilegio.objects.filter(activo=True).values_list("clave", flat=True)
            )
            return
        rows = ResponsabilidadUsuarioPrivilegio.objects.filter(
            responsabilidad_usuario__usuario=self.usuario,
            privilegio_programa__programa__activo=True,
            privilegio_programa__activo=True,
            privilegio_programa__privilegio__activo=True,
            responsabilidad_usuario__responsabilidad__activo=True,
        ).values_list(
            "privilegio_programa__programa__clave",
            "privilegio_programa__privilegio__clave",
            "responsabilidad_usuario__responsabilidad__nombre",
        )
        self._tuplas = set(rows)

    def get(self, programa_clave: str, responsabilidad_clave: str | None) -> list[str]:
        """Lista de claves de privilegios del usuario para (programa, responsabilidad).
        Si responsabilidad es None → cualquier responsabilidad."""
        self._cargar()
        if not self.usuario or not self.usuario.is_authenticated:
            return []
        if self.usuario.is_superuser:
            return list(self._claves_super or set())
        claves = set()
        for prog, priv, resp in self._tuplas:
            if prog != programa_clave:
                continue
            if responsabilidad_clave is None or resp == responsabilidad_clave:
                claves.add(priv)
        return list(claves)

    def tiene(
        self, programa_clave: str, privilegio_clave: str, responsabilidad_clave: str | None
    ) -> bool:
        return privilegio_clave in self.get(programa_clave, responsabilidad_clave)


class PrivilegiosCacheMiddleware:
    """Inyecta `request.privilegios` (instancia de PrivilegiosUsuario) por request."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.privilegios = PrivilegiosUsuario(getattr(request, "user", None))
        return self.get_response(request)
