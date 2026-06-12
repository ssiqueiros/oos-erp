from typing import cast

from django.shortcuts import render

from apps.generales.models import Empresa, Sucursal
from apps.seguridad.decorators import require_privilegio
from apps.seguridad.models import Programa
from apps.seguridad.utils import resolver_responsabilidad_activa


def _get_programa(clave: str) -> Programa | None:
    """Devuelve el Programa con la clave dada o None si no existe en BD todavía."""
    return Programa.objects.filter(clave=clave, activo=True).first()


def _privilegios_usuario(request, programa_clave: str) -> list[str]:
    """Devuelve la lista de claves de privilegios del usuario para el programa
    en la responsabilidad activa del request. Usa el cache del middleware."""
    responsabilidad = resolver_responsabilidad_activa(request, programa_clave)
    cache = getattr(request, "privilegios", None)
    if cache is None:
        return []
    return cast(list[str], cache.get(programa_clave, responsabilidad))


def _campos_meta(modelo) -> dict:
    """Devuelve metadata útil de cada campo del modelo (verbose_name, help_text, max_length).

    Sirve al template para mostrar labels y helper texts dinámicos sin hardcodear.
    Solo incluye campos editables concretos (excluye relaciones reverse y FKs de auditoría
    para mantenerlo enfocado).
    """
    meta = {}
    for f in modelo._meta.get_fields():
        if not getattr(f, "concrete", False):
            continue
        if f.name in {"id", "fecha_alta", "fecha_modificacion", "creado_por", "modificado_por"}:
            continue
        meta[f.name] = {
            "verbose_name": str(getattr(f, "verbose_name", "") or ""),
            "help_text": str(getattr(f, "help_text", "") or ""),
            "max_length": getattr(f, "max_length", None),
        }
    return meta


# ---------------------------------------------------------------------------
# Empresas y Sucursales (CRUD estándar)
# ---------------------------------------------------------------------------


@require_privilegio("GEN_EMPRESAS_LIST", "CONS")
def empresas_list(request):
    """Listado de empresas.

    Renderiza el shell HTML. Los datos los carga el JS de la pantalla
    consumiendo /api/generales/empresas/.
    """
    programa = _get_programa("GEN_EMPRESAS_LIST")
    privilegios = _privilegios_usuario(request, "GEN_EMPRESAS_LIST")
    return render(
        request,
        "generales/empresas/list.html",
        {
            "crumbs": [
                {"label": "Generales", "url": None},
                {"label": programa.nombre if programa else "Empresas", "url": None},
            ],
            "programa": programa,
            "privilegios": privilegios,
            "campos_meta": _campos_meta(Empresa),
        },
    )


@require_privilegio("GEN_SUCURSALES_LIST", "CONS")
def sucursales_list(request):
    """Listado de sucursales.

    Renderiza el shell HTML. Los datos los carga el JS de la pantalla
    consumiendo /api/generales/sucursales/.
    """
    programa = _get_programa("GEN_SUCURSALES_LIST")
    privilegios = _privilegios_usuario(request, "GEN_SUCURSALES_LIST")
    return render(
        request,
        "generales/sucursales/list.html",
        {
            "crumbs": [
                {"label": "Generales", "url": None},
                {"label": programa.nombre if programa else "Sucursales", "url": None},
            ],
            "programa": programa,
            "privilegios": privilegios,
            "campos_meta": _campos_meta(Sucursal),
        },
    )
