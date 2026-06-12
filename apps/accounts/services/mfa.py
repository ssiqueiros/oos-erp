"""
Lógica de verificación de segundo factor — épica 1.6-B.

Maneja los tres métodos del prototipo Claude Design:

- TOTP (Microsoft / Google Authenticator).
- Códigos de respaldo de un solo uso.
- OTP enviado por correo electrónico (6 dígitos, TTL configurable).

El secret TOTP se guarda cifrado con Fernet (settings.FERNET_KEY). Los códigos
de respaldo se almacenan **hasheados** en `SegundoFactor.codigos_backup`
(JSON array); el texto plano solo se devuelve al usuario una vez, en el
enrolamiento (épica 1.6-C). El OTP por correo vive en el cache (Redis) con
TTL corto; almacenamos el hash + el momento del último envío para soportar el
cooldown del botón "Reenviar".

El rate-limit por intentos fallidos vive en el propio `SegundoFactor`
(`contador_fallidos`, `bloqueado_hasta`) en paralelo a los del Usuario para
que el bloqueo del 2FA no fuerce a desactivar la cuenta.
"""

from __future__ import annotations

import io
import secrets
from datetime import timedelta
from urllib.parse import quote

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.cache import cache
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone

import pyotp
import qrcode
from cryptography.fernet import Fernet
from qrcode.image.svg import SvgPathImage

from apps.accounts.models import Usuario
from apps.seguridad.models import SegundoFactor
from apps.seguridad.parametros import (
    get_mfa_backup_codes_count,
    get_mfa_email_otp_resend_sec,
    get_mfa_email_otp_ttl_min,
    get_mfa_lockout_duration_min,
    get_mfa_max_failed_attempts,
    get_mfa_required,
)

# Cache keys (Redis) — todo se prefija con "mfa:" para localizar/purgar fácil
CACHE_KEY_EMAIL_OTP_HASH = "mfa:email_otp_hash:{user_id}"
CACHE_KEY_EMAIL_OTP_SENT_AT = "mfa:email_otp_sent_at:{user_id}"

ALFABETO_BACKUP = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sin 0/O/1/I/L para reducir errores


# ---------------------------------------------------------------------------
# Cifrado Fernet del secret TOTP
# ---------------------------------------------------------------------------


def _fernet() -> Fernet:
    return Fernet(
        settings.FERNET_KEY.encode()
        if isinstance(settings.FERNET_KEY, str)
        else settings.FERNET_KEY
    )


def cifrar_secret(plain: str) -> str:
    """Cifra el secret TOTP. Devuelve un string urlsafe-base64 listo para BD."""
    return _fernet().encrypt(plain.encode()).decode()


def descifrar_secret(cifrado: str) -> str:
    """Devuelve el secret TOTP en texto plano. Lanza InvalidToken si la key cambió."""
    return _fernet().decrypt(cifrado.encode()).decode()


# ---------------------------------------------------------------------------
# TOTP
# ---------------------------------------------------------------------------


def generar_secret_totp() -> str:
    """Genera un secret base32 de 32 caracteres listo para enrolar en Authenticator."""
    return pyotp.random_base32()


def verificar_totp(secret_plain: str, code: str, valid_window: int = 1) -> bool:
    """Valida `code` (6 dígitos) contra `secret_plain`. `valid_window=1` permite
    un paso de 30s arriba o abajo para tolerar drift de reloj.
    """
    if not code or not code.isdigit():
        return False
    return pyotp.TOTP(secret_plain).verify(code, valid_window=valid_window)


# ---------------------------------------------------------------------------
# Códigos de respaldo
# ---------------------------------------------------------------------------


def _generar_codigo_backup() -> str:
    """Devuelve un código formato `XXXX-XXXX` (8 chars + guion)."""
    bloque = "".join(secrets.choice(ALFABETO_BACKUP) for _ in range(8))
    return f"{bloque[:4]}-{bloque[4:]}"


def generar_codigos_backup(n: int | None = None) -> list[str]:
    """Genera `n` códigos de respaldo en texto plano (los muestra al usuario una sola vez)."""
    cantidad = n if n is not None else get_mfa_backup_codes_count()
    return [_generar_codigo_backup() for _ in range(cantidad)]


def hashear_codigos_backup(codigos: list[str]) -> list[str]:
    """Devuelve la lista de hashes correspondiente (la que se persiste en BD)."""
    return [make_password(_normalizar_codigo_backup(c)) for c in codigos]


def _normalizar_codigo_backup(code: str) -> str:
    """Quita espacios y guiones y pasa a mayúsculas para comparación uniforme."""
    return "".join(code.upper().split()).replace("-", "")


def consumir_codigo_backup(sf: SegundoFactor, code: str) -> bool:
    """Si `code` coincide con uno de los hashes guardados, lo elimina de
    `codigos_backup` y devuelve True. Si no, False (sin tocar BD).

    La comparación se hace contra el código **normalizado** (mayúsculas, sin
    guiones) para que el usuario pueda capturar `aaaa-bbbb`, `AAAABBBB` o
    `AAAA BBBB` indistintamente.
    """
    hashes = list(sf.codigos_backup or [])
    if not hashes or not code:
        return False
    normalizado = _normalizar_codigo_backup(code)
    for h in hashes:
        if check_password(normalizado, h):
            hashes.remove(h)
            sf.codigos_backup = hashes
            sf.save(update_fields=["codigos_backup"])
            return True
    return False


# ---------------------------------------------------------------------------
# OTP por correo electrónico
# ---------------------------------------------------------------------------


def _generar_codigo_email() -> str:
    """Devuelve un código numérico de 6 dígitos."""
    return f"{secrets.randbelow(1_000_000):06d}"


def enviar_codigo_email(usuario: Usuario) -> bool:
    """Genera un OTP de 6 dígitos, lo cachea hasheado con TTL y manda el correo.

    Devuelve True si el correo se envió, False si no había email o falló el SMTP.
    No revela al caller el código en plano — eso solo va al correo.
    """
    if not usuario.email:
        return False

    codigo = _generar_codigo_email()
    ttl_min = get_mfa_email_otp_ttl_min()
    cache.set(
        CACHE_KEY_EMAIL_OTP_HASH.format(user_id=usuario.pk),
        make_password(codigo),
        timeout=ttl_min * 60,
    )
    cache.set(
        CACHE_KEY_EMAIL_OTP_SENT_AT.format(user_id=usuario.pk),
        timezone.now().isoformat(),
        timeout=ttl_min * 60,
    )

    contexto = {"usuario": usuario, "codigo": codigo, "ttl_min": ttl_min}
    try:
        msg = EmailMultiAlternatives(
            subject="Tu código de verificación OOS Sistemas",
            body=render_to_string("emails/mfa_email_otp.txt", contexto),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[usuario.email],
        )
        msg.attach_alternative(render_to_string("emails/mfa_email_otp.html", contexto), "text/html")
        msg.send(fail_silently=False)
        return True
    except Exception:
        # El código ya quedó en cache; el usuario puede pedir reenvío.
        return False


def verificar_codigo_email(usuario: Usuario, codigo: str) -> bool:
    """Compara `codigo` contra el OTP hasheado en cache. Si match, lo invalida
    para impedir reuso. Devuelve True/False sin distinguir 'no había código' de
    'código mal' (anti-enumeración hacia el atacante)."""
    if not codigo or not codigo.isdigit():
        return False
    key = CACHE_KEY_EMAIL_OTP_HASH.format(user_id=usuario.pk)
    hashed = cache.get(key)
    if not hashed:
        return False
    if not check_password(codigo, hashed):
        return False
    # Consumido: invalidar para evitar reuso del mismo OTP.
    cache.delete(key)
    cache.delete(CACHE_KEY_EMAIL_OTP_SENT_AT.format(user_id=usuario.pk))
    return True


def segundos_para_reenvio_email(usuario: Usuario) -> int:
    """Cuántos segundos faltan para poder reenviar el OTP por correo.

    Devuelve 0 si ya se puede reenviar o si no hay envío previo registrado.
    """
    iso = cache.get(CACHE_KEY_EMAIL_OTP_SENT_AT.format(user_id=usuario.pk))
    if not iso:
        return 0
    from datetime import datetime

    enviado = datetime.fromisoformat(iso)
    cooldown = get_mfa_email_otp_resend_sec()
    transcurrido = (timezone.now() - enviado).total_seconds()
    restantes = int(cooldown - transcurrido)
    return max(0, restantes)


# ---------------------------------------------------------------------------
# Rate-limit y bloqueo del SegundoFactor
# ---------------------------------------------------------------------------


def mfa_esta_bloqueado(sf: SegundoFactor) -> bool:
    """True si el bloqueo automático del 2FA sigue vigente."""
    if not sf.bloqueado_hasta:
        return False
    return sf.bloqueado_hasta > timezone.now()


def registrar_intento_mfa_fallido(sf: SegundoFactor) -> tuple[bool, int]:
    """Suma 1 a `contador_fallidos`. Si alcanza el máximo, bloquea el SegundoFactor.

    Devuelve `(bloqueado_ahora, restantes)`. Igual contrato que el del login,
    pero el bloqueo solo afecta al 2FA (no a las credenciales del Usuario).
    """
    ahora = timezone.now()
    maximo = get_mfa_max_failed_attempts()
    sf.contador_fallidos = (sf.contador_fallidos or 0) + 1
    sf.ultima_verificacion_fallida = ahora
    update_fields = ["contador_fallidos", "ultima_verificacion_fallida"]

    bloqueado = False
    restantes = max(0, maximo - sf.contador_fallidos)
    if sf.contador_fallidos >= maximo:
        duracion = get_mfa_lockout_duration_min()
        sf.bloqueado_hasta = ahora + timedelta(minutes=duracion)
        sf.contador_fallidos = 0
        update_fields.append("bloqueado_hasta")
        bloqueado = True
        restantes = 0

    sf.save(update_fields=update_fields)
    return bloqueado, restantes


def reset_intentos_mfa(sf: SegundoFactor) -> None:
    """Limpia contador y bloqueo y registra la verificación exitosa.

    Se llama tras una verificación 2FA exitosa (cualquiera de los 3 métodos).
    """
    cambios = ["ultima_verificacion_exitosa"]
    sf.ultima_verificacion_exitosa = timezone.now()
    if sf.contador_fallidos:
        sf.contador_fallidos = 0
        cambios.append("contador_fallidos")
    if sf.bloqueado_hasta is not None:
        sf.bloqueado_hasta = None
        cambios.append("bloqueado_hasta")
    sf.save(update_fields=cambios)


# ---------------------------------------------------------------------------
# Helpers de alto nivel
# ---------------------------------------------------------------------------


def usuario_requiere_mfa(usuario: Usuario) -> bool:
    """True si el usuario debe pasar por la pantalla de verificación 2FA tras login.

    Política:
    1. Si tiene un `SegundoFactor.activo=True` → siempre se exige.
    2. Si no tiene 2FA activo pero `TipoUsuario.requiere_mfa=True` o
       `Parametro.MFA_REQUIRED=True` → debe enrolarse antes de continuar
       (la redirección al enrolamiento la maneja el view; aquí solo
        respondemos True).
    """
    sf = SegundoFactor.objects.filter(usuario=usuario, activo=True).first()
    if sf is not None:
        return True
    if usuario.tipo_usuario_id and usuario.tipo_usuario.requiere_mfa:
        return True
    return get_mfa_required()


def obtener_segundo_factor(usuario: Usuario) -> SegundoFactor | None:
    """Conveniencia para el view: devuelve el SegundoFactor del usuario o None."""
    return SegundoFactor.objects.filter(usuario=usuario).first()


# ---------------------------------------------------------------------------
# Enrolamiento (épica 1.6-C)
# ---------------------------------------------------------------------------


def generar_otpauth_uri(usuario: Usuario, secret_plain: str, issuer: str = "OOS Sistemas") -> str:
    """Construye la URI estándar `otpauth://` que las apps autenticadoras leen
    desde el QR. Formato definido por la Key URI specification de Google.

    El account-name es `<usuario>@oos.mx` (o el correo del usuario si lo tiene)
    para que el usuario distinga entre cuentas en su Authenticator.
    """
    account = usuario.email or f"{usuario.username}@oos.mx"
    label = f"{issuer}:{account}"
    return (
        f"otpauth://totp/{quote(label)}"
        f"?secret={secret_plain}&issuer={quote(issuer)}&algorithm=SHA1&digits=6&period=30"
    )


def generar_qr_svg(uri: str) -> str:
    """Devuelve un SVG (string) con el QR de la URI dada. Listo para inyectar
    como markup HTML.

    Usa `SvgPathImage` que produce un SVG vectorial nativo (no PNG ni base64),
    así no requiere Pillow ni base64-encoding en el template.
    """
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(uri)
    qr.make(fit=True)
    img = qr.make_image(image_factory=SvgPathImage)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode("utf-8")


def crear_o_actualizar_sf_pendiente(
    usuario: Usuario,
    tipo: str,
    secret_plain: str | None = None,
) -> SegundoFactor:
    """Crea o resetea un SegundoFactor inactivo para el enrolamiento.

    - `tipo`: SegundoFactor.Tipo.TOTP o EMAIL.
    - `secret_plain`: solo se usa para TOTP. Si se omite, se genera uno nuevo.

    Si el usuario ya tenía un SegundoFactor (activo o no), lo sobrescribe con
    `activo=False`, `contador_fallidos=0`, `bloqueado_hasta=None` y los
    `codigos_backup` se borran (se regenerarán al activar). Esto cubre el caso
    de reset por admin: el SF viejo ya fue eliminado por `resetear_2fa`, pero
    si por cualquier razón quedó uno colgando, lo limpiamos.
    """
    if tipo == SegundoFactor.Tipo.TOTP:
        if not secret_plain:
            secret_plain = generar_secret_totp()
        secret_cifrado = cifrar_secret(secret_plain)
    else:
        secret_cifrado = ""

    sf, _ = SegundoFactor.objects.update_or_create(
        usuario=usuario,
        defaults={
            "tipo": tipo,
            "secret_cifrado": secret_cifrado,
            "activo": False,
            "codigos_backup": None,
            "fecha_activacion": None,
            "ultima_verificacion_exitosa": None,
            "ultima_verificacion_fallida": None,
            "contador_fallidos": 0,
            "bloqueado_hasta": None,
        },
    )
    return sf


def activar_sf_y_generar_backup(sf: SegundoFactor) -> list[str]:
    """Marca el SegundoFactor como activo y genera/persiste los códigos de
    respaldo. Devuelve los códigos **en texto plano** para que el view los
    muestre al usuario una sola vez; en BD solo quedan hasheados.
    """
    codigos_plain = generar_codigos_backup()
    sf.codigos_backup = hashear_codigos_backup(codigos_plain)
    sf.activo = True
    sf.fecha_activacion = timezone.now()
    sf.save(
        update_fields=[
            "codigos_backup",
            "activo",
            "fecha_activacion",
        ]
    )
    return codigos_plain
