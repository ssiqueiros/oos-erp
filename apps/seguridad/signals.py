"""
Signals de autenticación — épica 1.22.

Pueblan `BitacoraAcceso` automáticamente desde los signals nativos de Django:
- `user_logged_in` → LOGIN_OK
- `user_logged_out` → LOGOUT
- `user_login_failed` → LOGIN_FALLIDO

La conexión se hace desde `SeguridadConfig.ready()` (apps.py).
"""

from __future__ import annotations

import logging

from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed

logger = logging.getLogger(__name__)


def _contexto_request(request) -> dict[str, str]:
    """Extrae IP, user_agent, session_key del request. Tolerante a request None."""
    if request is None:
        return {"ip": "", "user_agent": "", "session_key": ""}
    ip = (
        request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip()
        or request.META.get("REMOTE_ADDR", "")
        or ""
    )
    return {
        "ip": ip[:45],
        "user_agent": request.META.get("HTTP_USER_AGENT", "")[:1000],
        "session_key": getattr(getattr(request, "session", None), "session_key", "") or "",
    }


def _registrar(*, usuario, username_intentado, tipo, request, motivo=""):
    """Crea la entrada en BitacoraAcceso aislando errores."""
    from apps.seguridad.models import BitacoraAcceso

    ctx = _contexto_request(request)
    try:
        BitacoraAcceso.objects.create(
            usuario=usuario,
            username_intentado=(username_intentado or "")[:150],
            tipo=tipo,
            session_key=ctx["session_key"],
            ip=ctx["ip"],
            user_agent=ctx["user_agent"],
            motivo=motivo,
        )
    except Exception:
        logger.exception("BitacoraAcceso: error registrando %s para %s", tipo, username_intentado)


def on_user_logged_in(sender, request, user, **kwargs):
    _registrar(
        usuario=user,
        username_intentado=getattr(user, "username", ""),
        tipo="LOGIN_OK",
        request=request,
    )


def on_user_logged_out(sender, request, user, **kwargs):
    _registrar(
        usuario=user,
        username_intentado=getattr(user, "username", "") if user else "",
        tipo="LOGOUT",
        request=request,
    )


def on_user_login_failed(sender, credentials, request=None, **kwargs):
    username = ""
    if isinstance(credentials, dict):
        username = credentials.get("username") or credentials.get("email") or ""
    _registrar(
        usuario=None,
        username_intentado=username,
        tipo="LOGIN_FALLIDO",
        request=request,
        motivo="Credenciales inválidas",
    )


def registrar_signals_autenticacion() -> None:
    """Conecta los handlers a los signals nativos de auth."""
    user_logged_in.connect(on_user_logged_in, dispatch_uid="bitacora_user_logged_in")
    user_logged_out.connect(on_user_logged_out, dispatch_uid="bitacora_user_logged_out")
    user_login_failed.connect(on_user_login_failed, dispatch_uid="bitacora_user_login_failed")
