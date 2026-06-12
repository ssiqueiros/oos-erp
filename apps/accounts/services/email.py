"""
Activación y restablecimiento de password vía correo — épica 1.8-B.

Provee:
- `enviar_link(usuario, motivo)`: arma URL firmada con token y manda correo
  (texto + HTML) al usuario.
- `validar_token(uidb64, token)`: descodifica el uid y valida el token. Devuelve
  el `Usuario` si todo está correcto, o `None` si el link es inválido/expirado.

Motivos válidos:
- "activacion": cuenta nueva, primer establecimiento de contraseña.
- "restablecimiento": cuenta existente, admin solicita reset.

El token usa `PasswordResetTokenGenerator` de Django (firmado con SECRET_KEY +
hash del password actual + last_login). Cualquier cambio de password invalida
los tokens anteriores automáticamente.
"""

from __future__ import annotations

import logging

from django.conf import settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from apps.accounts.models import Usuario

logger = logging.getLogger(__name__)

MOTIVO_ACTIVACION = "activacion"
MOTIVO_RESTABLECIMIENTO = "restablecimiento"
MOTIVOS_VALIDOS = (MOTIVO_ACTIVACION, MOTIVO_RESTABLECIMIENTO)

_token_generator = PasswordResetTokenGenerator()


def _construir_url(usuario: Usuario, motivo: str) -> str:
    """URL absoluta del link de activación/restablecimiento.

    Forma: `<SITE_URL>/usuarios/<motivo>/<uidb64>/<token>/`
    """
    uidb64 = urlsafe_base64_encode(force_bytes(usuario.pk))
    token = _token_generator.make_token(usuario)
    url_name = "accounts:activar" if motivo == MOTIVO_ACTIVACION else "accounts:restablecer"
    path = reverse(url_name, kwargs={"uidb64": uidb64, "token": token})
    return f"{settings.SITE_URL.rstrip('/')}{path}"


def enviar_link(usuario: Usuario, motivo: str) -> bool:
    """Envía el correo con el link al usuario. Devuelve True si se envió, False si falló.

    No levanta excepciones — los errores quedan en `logger.exception`.
    """
    if motivo not in MOTIVOS_VALIDOS:
        logger.error("enviar_link: motivo inválido '%s'", motivo)
        return False
    if not usuario.email:
        logger.warning("enviar_link: usuario %s no tiene email", usuario.pk)
        return False

    url = _construir_url(usuario, motivo)
    contexto = {
        "usuario": usuario,
        "url": url,
        "ttl_horas": max(settings.PASSWORD_RESET_TIMEOUT // 3600, 1),
        "site_url": settings.SITE_URL,
    }
    if motivo == MOTIVO_ACTIVACION:
        asunto = "Activa tu cuenta de OOS Sistemas"
        plantilla_base = "emails/activacion"
    else:
        asunto = "Restablece tu contraseña de OOS Sistemas"
        plantilla_base = "emails/restablecimiento"

    cuerpo_texto = render_to_string(f"{plantilla_base}.txt", contexto)
    cuerpo_html = render_to_string(f"{plantilla_base}.html", contexto)
    try:
        mensaje = EmailMultiAlternatives(
            subject=asunto,
            body=cuerpo_texto,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[usuario.email],
        )
        mensaje.attach_alternative(cuerpo_html, "text/html")
        mensaje.send(fail_silently=False)
        return True
    except Exception:
        logger.exception("enviar_link: error mandando %s a %s", motivo, usuario.email)
        return False


def validar_token(uidb64: str, token: str) -> Usuario | None:
    """Descodifica `uidb64` y valida el `token`. Devuelve el Usuario o None."""
    try:
        uid = force_str(urlsafe_base64_decode(uidb64))
        usuario = Usuario.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, Usuario.DoesNotExist):
        return None
    if not _token_generator.check_token(usuario, token):
        return None
    return usuario
