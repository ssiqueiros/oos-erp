"""
Decorador @require_privilegio para vistas Django.

Valida que el usuario autenticado tenga el privilegio solicitado sobre el programa,
dentro de la Responsabilidad activa del request.

Resolución de la Responsabilidad activa (orden):
1. `request.session["responsabilidad_activa"]` si la pantalla la setea (futuro selector UI).
2. Fallback: `Programa.nombre_modulo` (la "aplicación" del programa).

Uso:
    @require_privilegio("GEN_EMPRESAS_LIST", "CONS")
    def empresas_list(request):
        ...
"""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from apps.seguridad.utils import resolver_responsabilidad_activa


def require_privilegio(programa_clave: str, privilegio_clave: str):
    """Bloquea la vista con 403 si el usuario no tiene el privilegio."""

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def _wrapped(request, *args, **kwargs):
            responsabilidad = resolver_responsabilidad_activa(request, programa_clave)
            cache = getattr(request, "privilegios", None)
            autorizado = False
            if cache is not None:
                autorizado = cache.tiene(programa_clave, privilegio_clave, responsabilidad)
            if not autorizado:
                return render(
                    request,
                    "errors/sin_privilegio.html",
                    {
                        "programa_clave": programa_clave,
                        "privilegio_clave": privilegio_clave,
                        "responsabilidad_clave": responsabilidad,
                    },
                    status=403,
                )
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator
