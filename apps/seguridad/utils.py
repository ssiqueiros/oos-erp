"""
Lógica central de privilegios OOS Sistemas.

Reemplaza al `getPrivilegioPrograma` de EPAA con dos diferencias:
1. Usa `responsabilidad__nombre` en lugar de hardcodear por módulo.
2. Cachea por request vía `apps.seguridad.middleware.PrivilegiosCacheMiddleware`,
   así una pantalla típica hace 1 sola query a BD en lugar de N.
"""

from __future__ import annotations

from django.contrib.auth import get_user_model

from apps.seguridad.models import PrivilegioPrograma, Programa, ResponsabilidadUsuarioPrivilegio

User = get_user_model()


def get_privilegios(
    usuario,
    programa_clave: str,
    responsabilidad_clave: str | None,
) -> list[str]:
    """Devuelve la lista de claves de privilegios que tiene el usuario
    sobre `(programa, responsabilidad)`.

    - Si `usuario` no está autenticado → `[]`.
    - Si `usuario.is_superuser=True` → todos los privilegios activos del programa
      (bypass técnico).
    - Si `responsabilidad_clave` es None → busca en TODAS las responsabilidades
      asignadas al usuario (resolución global).
    """
    if not usuario or not getattr(usuario, "is_authenticated", False):
        return []

    if usuario.is_superuser:
        # Bypass: tiene todos los privilegios DEFINIDOS para el programa
        # (no toda la tabla Privilegio, sino los que existen como PrivilegioPrograma).
        return list(
            PrivilegioPrograma.objects.filter(
                programa__clave=programa_clave,
                programa__activo=True,
                activo=True,
                privilegio__activo=True,
            )
            .values_list("privilegio__clave", flat=True)
            .distinct()
        )

    qs = ResponsabilidadUsuarioPrivilegio.objects.filter(
        responsabilidad_usuario__usuario=usuario,
        privilegio_programa__programa__clave=programa_clave,
        privilegio_programa__programa__activo=True,
        privilegio_programa__activo=True,
        privilegio_programa__privilegio__activo=True,
    )
    if responsabilidad_clave:
        qs = qs.filter(
            responsabilidad_usuario__responsabilidad__nombre=responsabilidad_clave,
            responsabilidad_usuario__responsabilidad__activo=True,
        )
    return list(qs.values_list("privilegio_programa__privilegio__clave", flat=True).distinct())


def tiene_privilegio(
    usuario,
    programa_clave: str,
    privilegio_clave: str,
    responsabilidad_clave: str | None,
) -> bool:
    """Atajo: ¿tiene el usuario este privilegio sobre este programa
    en esta responsabilidad?"""
    return privilegio_clave in get_privilegios(usuario, programa_clave, responsabilidad_clave)


def resolver_responsabilidad_activa(request, programa_clave: str | None = None) -> str | None:
    """Devuelve la clave de la Responsabilidad activa del request.

    Orden de resolución:
    1. `request.session["responsabilidad_activa"]` si el usuario la seleccionó (futuro selector UI).
    2. Fallback: el `nombre_modulo` (aplicación) del Programa que se está visitando.
    3. None si no se puede determinar.
    """
    if hasattr(request, "session"):
        en_sesion = request.session.get("responsabilidad_activa")
        if isinstance(en_sesion, str) and en_sesion:
            return en_sesion

    if programa_clave:
        prog = (
            Programa.objects.filter(clave=programa_clave, activo=True).only("nombre_modulo").first()
        )
        if prog and prog.nombre_modulo:
            return prog.nombre_modulo

    return None
