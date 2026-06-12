"""
Lógica de bloqueo por intentos y caducidad de password — épica 1.6.

Centraliza las reglas que dispara la pantalla de Login:

- Conteo y bloqueo automático tras N intentos fallidos consecutivos. Tanto N
  como la duración del bloqueo viven en la tabla Parametro
  (`MAX_LOGIN_ATTEMPTS`, `LOCKOUT_DURATION_MIN`) para que admin pueda ajustarlas
  sin tocar código ni redeploy.

- Caducidad de password: el TipoUsuario asignado al Usuario gana sobre el
  parámetro global `PASSWORD_EXPIRY_DAYS`. Esto permite políticas distintas por
  categoría (ADMIN cada 30 días, EMPLEADO cada 90, INVITADO sin caducidad).

Las funciones son agnósticas de request/HTTP — el view las llama y traduce el
resultado a redirect o mensaje en pantalla.
"""

from __future__ import annotations

from datetime import timedelta

from django.utils import timezone

from apps.accounts.models import Usuario
from apps.seguridad.parametros import (
    get_intentos_reset_horas,
    get_lockout_duration_min,
    get_max_login_attempts,
    get_password_expiry_days,
)


def usuario_esta_bloqueado(usuario: Usuario) -> bool:
    """True si el usuario tiene un bloqueo automático todavía vigente."""
    if not usuario.bloqueado_hasta:
        return False
    return usuario.bloqueado_hasta > timezone.now()


def registrar_intento_fallido(usuario: Usuario) -> tuple[bool, int]:
    """Suma 1 a `intentos_fallidos`. Si alcanza el máximo, bloquea al usuario.

    Antes de incrementar, aplica el reset por tiempo: si pasó más de
    `INTENTOS_FALLIDOS_RESET_HORAS` desde el último intento fallido, el contador
    vuelve a 0 (la ventana caducó). Valor 0 desactiva el reset por tiempo.

    Devuelve `(bloqueado_ahora, restantes)`:
    - `bloqueado_ahora`: True si este intento gatilló el bloqueo automático.
    - `restantes`: cuántos intentos quedan antes del bloqueo. 0 si quedó
      bloqueado en este intento.

    Al bloquear, `intentos_fallidos` se reinicia a 0 para que el siguiente
    ciclo (tras desbloqueo o login exitoso) parta limpio.
    """
    ahora = timezone.now()
    ventana_horas = get_intentos_reset_horas()
    if (
        ventana_horas > 0
        and usuario.fecha_ultimo_intento_fallido is not None
        and ahora - usuario.fecha_ultimo_intento_fallido > timedelta(hours=ventana_horas)
    ):
        usuario.intentos_fallidos = 0

    maximo = get_max_login_attempts()
    usuario.intentos_fallidos = (usuario.intentos_fallidos or 0) + 1
    usuario.fecha_ultimo_intento_fallido = ahora
    update_fields = ["intentos_fallidos", "fecha_ultimo_intento_fallido"]

    bloqueado = False
    restantes = max(0, maximo - usuario.intentos_fallidos)
    if usuario.intentos_fallidos >= maximo:
        duracion = get_lockout_duration_min()
        usuario.bloqueado_hasta = ahora + timedelta(minutes=duracion)
        usuario.intentos_fallidos = 0
        update_fields.append("bloqueado_hasta")
        bloqueado = True
        restantes = 0

    usuario.save(update_fields=update_fields)
    return bloqueado, restantes


def reset_intentos(usuario: Usuario) -> None:
    """Limpia contador, bloqueo y timestamp de último fallo. Se llama tras
    login exitoso o tras cambio de password exitoso.
    """
    cambios = []
    if usuario.intentos_fallidos:
        usuario.intentos_fallidos = 0
        cambios.append("intentos_fallidos")
    if usuario.bloqueado_hasta is not None:
        usuario.bloqueado_hasta = None
        cambios.append("bloqueado_hasta")
    if usuario.fecha_ultimo_intento_fallido is not None:
        usuario.fecha_ultimo_intento_fallido = None
        cambios.append("fecha_ultimo_intento_fallido")
    if cambios:
        usuario.save(update_fields=cambios)


def password_caducado(usuario: Usuario) -> bool:
    """True si la contraseña del usuario ya pasó su ventana de vigencia.

    Precedencia:
    1. `TipoUsuario.dias_caducidad_password` si está definido (incluye 0 = nunca).
    2. `Parametro.PASSWORD_EXPIRY_DAYS` global como fallback.
    3. Si ambos son None o 0, no hay caducidad.

    Si el usuario nunca ha cambiado su password (`fecha_ultimo_cambio_password`
    NULL), se considera vigente — el flujo de activación/restablecimiento ya
    cubre ese hueco antes de llegar aquí.
    """
    if not usuario.fecha_ultimo_cambio_password:
        return False

    dias = None
    if usuario.tipo_usuario_id and usuario.tipo_usuario.dias_caducidad_password is not None:
        dias = usuario.tipo_usuario.dias_caducidad_password
    else:
        dias = get_password_expiry_days()

    if not dias or dias <= 0:
        return False

    edad = timezone.now() - usuario.fecha_ultimo_cambio_password
    return edad > timedelta(days=dias)
