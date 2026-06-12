"""Handler global de excepciones DRF para OOS Sistemas.

Configurado en `REST_FRAMEWORK["EXCEPTION_HANDLER"]` para que aplique a TODOS
los viewsets actuales y futuros sin que cada uno tenga que opt-in.

Traducciones soportadas:
  - `django.db.models.ProtectedError` → 409 con mensaje legible
    (intentar eliminar un registro referenciado por FK on_delete=PROTECT)

Cualquier otra excepción cae al handler default de DRF, que maneja
ValidationError, NotFound, PermissionDenied, etc. con su comportamiento normal.
"""

from __future__ import annotations

from django.db.models import ProtectedError

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_default_handler


def oos_exception_handler(exc, context):
    """Handler de excepciones global con traducciones OOS."""
    if isinstance(exc, ProtectedError):
        count = len(exc.protected_objects)
        registros = "registro" if count == 1 else "registros"
        usado_por = "lo usa" if count == 1 else "lo usan"
        return Response(
            {
                "detail": (
                    f"No se puede eliminar porque {count} {registros} {usado_por}. "
                    "Inactívalo en lugar de eliminarlo."
                )
            },
            status=status.HTTP_409_CONFLICT,
        )

    # Cualquier otra excepción → handler default de DRF
    return drf_default_handler(exc, context)
