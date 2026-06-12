"""Helpers para leer Parametro global del sistema con fallback seguro.

Patrón: cada helper devuelve un valor tipado, lee el Parametro por clave y
aplica un default si no existe. Nunca lanza excepción — los parámetros son
configuración blanda y la app debe arrancar aunque la tabla esté vacía.
"""

from __future__ import annotations

from apps.seguridad.models import Parametro

# Claves de Parametro conocidas (centralizadas para evitar typos)
KEY_EMAIL_DOMAINS_ALLOWED = "EMAIL_DOMAINS_ALLOWED"
KEY_MAX_LOGIN_ATTEMPTS = "MAX_LOGIN_ATTEMPTS"
KEY_LOCKOUT_DURATION_MIN = "LOCKOUT_DURATION_MIN"
KEY_PASSWORD_EXPIRY_DAYS = "PASSWORD_EXPIRY_DAYS"  # noqa: S105 — clave de Parametro, no password
KEY_PASSWORD_HISTORY_SIZE = "PASSWORD_HISTORY_SIZE"  # noqa: S105 — clave de Parametro, no password
KEY_INTENTOS_RESET_HORAS = "INTENTOS_FALLIDOS_RESET_HORAS"
KEY_MFA_REQUIRED = "MFA_REQUIRED"
KEY_MFA_MAX_FAILED_ATTEMPTS = "MFA_MAX_FAILED_ATTEMPTS"
KEY_MFA_BACKUP_CODES_COUNT = "MFA_BACKUP_CODES_COUNT"
KEY_MFA_LOCKOUT_DURATION_MIN = "MFA_LOCKOUT_DURATION_MIN"
KEY_MFA_EMAIL_OTP_TTL_MIN = "MFA_EMAIL_OTP_TTL_MIN"
KEY_MFA_EMAIL_OTP_RESEND_SEC = "MFA_EMAIL_OTP_RESEND_SEC"

# Defaults aplicados cuando el Parametro no existe en BD
DEFAULT_EMAIL_DOMAINS = ("oos.mx",)
DEFAULT_MAX_LOGIN_ATTEMPTS = 5
DEFAULT_LOCKOUT_DURATION_MIN = 15
DEFAULT_PASSWORD_EXPIRY_DAYS = 90
DEFAULT_PASSWORD_HISTORY_SIZE = 5
DEFAULT_INTENTOS_RESET_HORAS = 24
DEFAULT_MFA_MAX_FAILED_ATTEMPTS = 5
DEFAULT_MFA_BACKUP_CODES_COUNT = 10
DEFAULT_MFA_LOCKOUT_DURATION_MIN = 15
DEFAULT_MFA_EMAIL_OTP_TTL_MIN = 10
DEFAULT_MFA_EMAIL_OTP_RESEND_SEC = 45


def _get_bool(clave: str, default: bool) -> bool:
    """Lee un Parametro booleano activo. Acepta '1', 'true', 'yes' (case-insensitive)."""
    try:
        valor = (
            Parametro.objects.filter(clave=clave, activo=True)
            .values_list("valor", flat=True)
            .first()
        )
    except Exception:
        valor = None
    if valor is None:
        return default
    return str(valor).strip().lower() in {"1", "true", "yes", "si", "sí"}


def _get_int(clave: str, default: int) -> int:
    """Lee un Parametro int activo. Si no existe o falla parseo, devuelve `default`."""
    try:
        valor = (
            Parametro.objects.filter(clave=clave, activo=True)
            .values_list("valor", flat=True)
            .first()
        )
    except Exception:
        valor = None
    if valor is None:
        return default
    try:
        return int(str(valor).strip())
    except (TypeError, ValueError):
        return default


def get_email_domains_allowed() -> list[str]:
    """Lista de dominios permitidos para el correo de usuario.

    Lee `Parametro.EMAIL_DOMAINS_ALLOWED` (CSV, ej. "oos.mx,oos.mx") y devuelve
    cada dominio en minúsculas. Si no existe el parámetro o está vacío, devuelve
    los defaults para que la validación no se rompa al arrancar.
    """
    try:
        valor = (
            Parametro.objects.filter(clave=KEY_EMAIL_DOMAINS_ALLOWED, activo=True)
            .values_list("valor", flat=True)
            .first()
        )
    except Exception:  # — defensivo: BD vacía, migración pendiente, etc.
        valor = None

    if not valor:
        return list(DEFAULT_EMAIL_DOMAINS)

    dominios = [d.strip().lower() for d in str(valor).split(",") if d.strip()]
    return dominios or list(DEFAULT_EMAIL_DOMAINS)


def get_max_login_attempts() -> int:
    """Intentos fallidos consecutivos permitidos antes de bloquear al usuario.

    Lee `Parametro.MAX_LOGIN_ATTEMPTS`. Default: 5.
    """
    return _get_int(KEY_MAX_LOGIN_ATTEMPTS, DEFAULT_MAX_LOGIN_ATTEMPTS)


def get_lockout_duration_min() -> int:
    """Minutos que dura el bloqueo automático tras superar MAX_LOGIN_ATTEMPTS.

    Lee `Parametro.LOCKOUT_DURATION_MIN`. Default: 15.
    """
    return _get_int(KEY_LOCKOUT_DURATION_MIN, DEFAULT_LOCKOUT_DURATION_MIN)


def get_password_expiry_days() -> int:
    """Días tras los cuales la contraseña caduca, en ausencia de override por TipoUsuario.

    Lee `Parametro.PASSWORD_EXPIRY_DAYS`. Default: 90. Valor 0 = nunca caduca.
    """
    return _get_int(KEY_PASSWORD_EXPIRY_DAYS, DEFAULT_PASSWORD_EXPIRY_DAYS)


def get_password_history_size() -> int:
    """Cantidad de passwords pasados a comparar contra el nuevo (anti-reuso).

    Lee `Parametro.PASSWORD_HISTORY_SIZE`. Default: 5.
    """
    return _get_int(KEY_PASSWORD_HISTORY_SIZE, DEFAULT_PASSWORD_HISTORY_SIZE)


def get_intentos_reset_horas() -> int:
    """Ventana sin intentos fallidos tras la cual el contador se reinicia.

    Lee `Parametro.INTENTOS_FALLIDOS_RESET_HORAS`. Default: 24.
    Valor 0 desactiva el reset por tiempo (los intentos solo se resetean por
    login/cambio de pwd exitoso o al aplicarse el bloqueo automático).
    """
    return _get_int(KEY_INTENTOS_RESET_HORAS, DEFAULT_INTENTOS_RESET_HORAS)


def get_mfa_required() -> bool:
    """Si True, todos los usuarios deben configurar 2FA antes de entrar al sistema.

    Lee `Parametro.MFA_REQUIRED`. Default: False (solo aplica a TipoUsuario.requiere_mfa=True).
    """
    return _get_bool(KEY_MFA_REQUIRED, False)


def get_mfa_max_failed_attempts() -> int:
    """Intentos MFA fallidos consecutivos antes de bloquear el SegundoFactor.

    Lee `Parametro.MFA_MAX_FAILED_ATTEMPTS`. Default: 5.
    """
    return _get_int(KEY_MFA_MAX_FAILED_ATTEMPTS, DEFAULT_MFA_MAX_FAILED_ATTEMPTS)


def get_mfa_backup_codes_count() -> int:
    """Cantidad de códigos de respaldo que se generan al activar 2FA.

    Lee `Parametro.MFA_BACKUP_CODES_COUNT`. Default: 10.
    """
    return _get_int(KEY_MFA_BACKUP_CODES_COUNT, DEFAULT_MFA_BACKUP_CODES_COUNT)


def get_mfa_lockout_duration_min() -> int:
    """Minutos que dura el bloqueo automático del SegundoFactor tras superar
    `MFA_MAX_FAILED_ATTEMPTS`.

    Lee `Parametro.MFA_LOCKOUT_DURATION_MIN`. Default: 15.
    """
    return _get_int(KEY_MFA_LOCKOUT_DURATION_MIN, DEFAULT_MFA_LOCKOUT_DURATION_MIN)


def get_mfa_email_otp_ttl_min() -> int:
    """Vigencia (minutos) del código OTP enviado por correo electrónico.

    Lee `Parametro.MFA_EMAIL_OTP_TTL_MIN`. Default: 10.
    """
    return _get_int(KEY_MFA_EMAIL_OTP_TTL_MIN, DEFAULT_MFA_EMAIL_OTP_TTL_MIN)


def get_mfa_email_otp_resend_sec() -> int:
    """Cooldown (segundos) entre re-envíos del OTP por correo electrónico.

    Lee `Parametro.MFA_EMAIL_OTP_RESEND_SEC`. Default: 45.
    """
    return _get_int(KEY_MFA_EMAIL_OTP_RESEND_SEC, DEFAULT_MFA_EMAIL_OTP_RESEND_SEC)
