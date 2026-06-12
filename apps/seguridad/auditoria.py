"""
Auditoría operativa — épica 1.22.

Provee:
- `BitacoraContextMiddleware`: guarda el request actual en thread-local
  para que los signals de modelos puedan leer IP, user_agent, session_key
  y user sin tener que pasarlos por parámetro.
- Registry `MODELO_A_PROGRAMA`: declara qué modelos disparan auto-log y
  a qué `Programa.clave` se asocian.
- Handlers `pre_save`/`post_save`/`post_delete` que escriben en
  `BitacoraAccion` con `datos_antes`/`datos_despues` sanitizados.
- `log_accion()`: helper público para acciones no-CRUD (EXPORT, AUTORIZAR,
  REENVIAR_LINK, RESETEAR_2FA, etc.).
- `registrar_signals()`: conecta los signals al arranque (lo llama
  `SeguridadConfig.ready()`).

Decisiones (ADR — épica 1.22):
- READ no se loggea automáticamente (volaría la tabla); es opt-in vía `log_accion()`.
- Modelos auditados controlados por registry explícito, no por herencia.
- Campos sensibles (`password`, `secret_cifrado`, etc.) se reemplazan por "***".
"""

from __future__ import annotations

import logging
import threading
from typing import Any

from django.db.models import Model
from django.db.models.signals import post_delete, post_save, pre_save
from django.forms.models import model_to_dict

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Thread-local: request actual
# ---------------------------------------------------------------------------

_request_storage = threading.local()


def get_current_request():
    """Devuelve el request HTTP activo, o None si no hay (ej. management command)."""
    return getattr(_request_storage, "value", None)


class BitacoraContextMiddleware:
    """Guarda el request activo en thread-local para los signals de auditoría.

    Debe ir DESPUÉS de `AuthenticationMiddleware` y `SessionMiddleware` para
    que `request.user` y `request.session.session_key` estén disponibles.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        _request_storage.value = request
        try:
            return self.get_response(request)
        finally:
            _request_storage.value = None


# ---------------------------------------------------------------------------
# Registry: qué modelos se auditan y a qué Programa pertenecen
# ---------------------------------------------------------------------------
# Mantener sincronizado con la decisión documentada en la épica 1.22.
# Los modelos se referencian como string ("app_label.ModelName") para evitar
# imports circulares al cargarse Django.

MODELO_A_PROGRAMA: dict[str, str] = {
    "accounts.Usuario": "SEG_USUARIOS_LIST",
    "accounts.TipoUsuario": "SEG_TIPOS_USUARIO_LIST",
    "seguridad.ResponsabilidadUsuario": "SEG_RESP_USU_LIST",
    "seguridad.ResponsabilidadUsuarioPrivilegio": "SEG_RESP_USU_LIST",
    "seguridad.Parametro": "SEG_PARAMETROS_LIST",
    "seguridad.UsuarioSucursal": "SEG_USU_SUCURSAL_LIST",
    "seguridad.SegundoFactor": "SEG_SEGUNDO_FACTOR",
    "seguridad.Programa": "SEG_PROGRAMAS_LIST",
    "seguridad.PrivilegioPrograma": "SEG_PROGRAMAS_LIST",
    "seguridad.Subprograma": "SEG_PROGRAMAS_LIST",
    "seguridad.Privilegio": "SEG_PRIVILEGIOS_LIST",
    # Pantallas pendientes (épica 1.9 Responsabilidades, épica 1.43 Mi Cuenta):
    # las claves SEG_RESP_LIST y SEG_MI_CUENTA aún no existen como Programa en BD;
    # el handler de auditoría no falla por eso (loggea warning y omite la fila).
    # Cuando se sembren los Programas de esas pantallas, la auditoría se activa sola.
    "seguridad.Responsabilidad": "SEG_RESP_LIST",
    "seguridad.Menu": "SEG_RESP_LIST",
    "seguridad.MenuPrograma": "SEG_RESP_LIST",
    "seguridad.ConfiguracionCorreoUsuario": "SEG_MI_CUENTA",
    "generales.Sucursal": "GEN_SUCURSALES_LIST",
    "generales.Empresa": "GEN_EMPRESAS_LIST",
}

# Mapping accion → privilegio.clave (para llenar BitacoraAccion.privilegio).
# Si el privilegio no existe en BD, se loggea None (la FK lo permite).
ACCION_A_PRIVILEGIO: dict[str, str] = {
    "CREATE": "ALTA",
    "UPDATE": "MOD",
    "DELETE": "DEL",
    "EXPORT": "EXP",
    "PRINT": "IMP",
    "AUTORIZAR": "AUTORIZAR",
    "EJECUTAR": "AUTORIZAR",
    # Acciones custom de Usuario (épica 1.22, ADR-06):
    "REENVIAR_LINK": "MOD",
    "INACTIVAR": "DEL",
    "REACTIVAR": "MOD",
    "RESETEAR_2FA": "MOD",
    # Acciones custom de Usuario (épica 1.8-B):
    "CANCELAR_INVITACION": "DEL",
    "RESTABLECER_PWD": "MOD",
}

# Campos cuyo valor NO se guarda en datos_antes/datos_despues.
# Aplica también a cualquier FK terminada en estos sufijos (heurística simple).
CAMPOS_SENSIBLES: set[str] = {
    "password",
    "secret_cifrado",
    "password_cifrado",
    "codigos_backup",
}

# `save(update_fields=[...])` cuyo set sea subconjunto de éste NO se audita.
# Son campos que Django (o el propio sistema) actualiza por su cuenta sin que
# nadie haya tocado un formulario — registrarlos genera ruido y entradas
# fantasma de UPDATE en la bitácora.
CAMPOS_RUIDO_UPDATE: set[str] = {
    "last_login",  # Django lo actualiza al login exitoso
    "intentos_fallidos",  # contador interno de intentos
    "bloqueado_hasta",  # bloqueo automático tras N fallos
}

# Snapshot pre_save por (model_label, pk) en thread-local. Se llena en pre_save
# y se consume en post_save para calcular `datos_antes`.
_snapshots = threading.local()


def _snapshots_dict() -> dict:
    if not hasattr(_snapshots, "value"):
        _snapshots.value = {}
    return _snapshots.value


# ---------------------------------------------------------------------------
# Sanitización + serialización
# ---------------------------------------------------------------------------


def _sanitizar(data: dict[str, Any]) -> dict[str, Any]:
    """Reemplaza los valores de campos sensibles por '***'."""
    return {k: ("***" if k in CAMPOS_SENSIBLES else v) for k, v in data.items()}


def _serializar_instance(instance: Model) -> dict[str, Any]:
    """Convierte una instancia a dict serializable JSON-compatible.

    `model_to_dict` ya filtra campos no editables; convertimos lo restante a
    `str` cuando no es JSON-serializable trivial (fechas, decimals, files).
    """
    raw = model_to_dict(instance)
    out: dict[str, Any] = {}
    for k, v in raw.items():
        if v is None or isinstance(v, (bool, int, float, str)):
            out[k] = v
        else:
            out[k] = str(v)
    return _sanitizar(out)


# ---------------------------------------------------------------------------
# Resolución de Programa y request context
# ---------------------------------------------------------------------------


def _resolver_programa(modelo_label: str):
    """Devuelve la instancia de `Programa` cuya `clave` corresponde al modelo.
    Retorna None si no está en el registry o si no existe el Programa en BD.
    """
    clave = MODELO_A_PROGRAMA.get(modelo_label)
    if not clave:
        return None
    # Import diferido para evitar AppRegistryNotReady al cargar el módulo.
    from apps.seguridad.models import Programa

    return Programa.objects.filter(clave=clave, activo=True).only("id").first()


def _resolver_privilegio(accion_clave: str):
    """Devuelve la instancia de `Privilegio` mapeada a la acción, o None."""
    clave = ACCION_A_PRIVILEGIO.get(accion_clave)
    if not clave:
        return None
    from apps.seguridad.models import Privilegio

    return Privilegio.objects.filter(clave=clave, activo=True).only("id").first()


def _datos_del_request(request) -> dict[str, str]:
    """Extrae IP, user_agent, session_key del request actual.

    Si no hay request (management command, shell, signal interno), devuelve dict vacío.
    """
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


# ---------------------------------------------------------------------------
# API pública: log_accion (para acciones que NO son CRUD automático)
# ---------------------------------------------------------------------------


def log_accion(
    request,
    programa_clave: str,
    accion: str,
    *,
    privilegio_clave: str | None = None,
    descripcion: str = "",
    tabla_afectada: str = "",
    registro_id: int | None = None,
    datos_antes: dict | None = None,
    datos_despues: dict | None = None,
) -> None:
    """Registra una entrada en BitacoraAccion para una acción explícita.

    Pensado para acciones no-CRUD: EXPORT, AUTORIZAR, EJECUTAR, REENVIAR_LINK,
    INACTIVAR, REACTIVAR, RESETEAR_2FA, etc. El CRUD se loggea solo vía signals.

    Si el request o el usuario no son válidos no se registra nada (no levanta).
    """
    from apps.seguridad.models import BitacoraAccion, Programa

    if request is None or not getattr(getattr(request, "user", None), "is_authenticated", False):
        return

    programa = Programa.objects.filter(clave=programa_clave, activo=True).only("id").first()
    if programa is None:
        logger.warning("log_accion: Programa '%s' no existe; se omite el registro.", programa_clave)
        return

    privilegio = None
    if privilegio_clave or accion in ACCION_A_PRIVILEGIO:
        from apps.seguridad.models import Privilegio

        clave_priv = privilegio_clave or ACCION_A_PRIVILEGIO.get(accion)
        if clave_priv:
            privilegio = Privilegio.objects.filter(clave=clave_priv, activo=True).only("id").first()

    ctx = _datos_del_request(request)
    try:
        BitacoraAccion.objects.create(
            usuario=request.user,
            programa=programa,
            privilegio=privilegio,
            session_key=ctx["session_key"],
            tabla_afectada=tabla_afectada,
            registro_id=registro_id,
            accion=accion,
            datos_antes=_sanitizar(datos_antes) if datos_antes else None,
            datos_despues=_sanitizar(datos_despues) if datos_despues else None,
            descripcion=descripcion,
            ip=ctx["ip"],
        )
    except Exception:
        # Auditoría nunca debe tumbar la operación de negocio.
        logger.exception("log_accion: error registrando BitacoraAccion.")


# ---------------------------------------------------------------------------
# Signal handlers: CRUD automático
# ---------------------------------------------------------------------------


def _modelo_label(sender) -> str:
    return f"{sender._meta.app_label}.{sender.__name__}"


def _esta_auditado(sender) -> bool:
    return _modelo_label(sender) in MODELO_A_PROGRAMA


def _es_update_de_ruido(kwargs) -> bool:
    """True si `save(update_fields=[...])` solo toca campos automáticos del sistema."""
    update_fields = kwargs.get("update_fields")
    if not update_fields:
        return False
    return set(update_fields).issubset(CAMPOS_RUIDO_UPDATE)


def _pre_save_handler(sender, instance, **kwargs):
    if not _esta_auditado(sender):
        return
    if instance.pk is None:
        return
    if _es_update_de_ruido(kwargs):
        return
    try:
        anterior = sender.objects.filter(pk=instance.pk).first()
    except Exception:
        anterior = None
    if anterior is None:
        return
    _snapshots_dict()[(_modelo_label(sender), instance.pk)] = _serializar_instance(anterior)


def _registrar_bitacora_accion(
    sender,
    instance,
    accion: str,
    datos_antes: dict | None,
    datos_despues: dict | None,
):
    """Inserta la entrada en BitacoraAccion. Aísla errores para no tumbar el save."""
    request = get_current_request()
    user = getattr(request, "user", None) if request else None
    if user is None or not getattr(user, "is_authenticated", False):
        return  # sin usuario autenticado no auditamos (createsuperuser, fixtures, shell)

    label = _modelo_label(sender)
    programa = _resolver_programa(label)
    if programa is None:
        return  # registry desactualizado o Programa no creado todavía

    from apps.seguridad.models import BitacoraAccion

    ctx = _datos_del_request(request)
    privilegio = _resolver_privilegio(accion)
    try:
        BitacoraAccion.objects.create(
            usuario=user,
            programa=programa,
            privilegio=privilegio,
            session_key=ctx["session_key"],
            tabla_afectada=sender._meta.db_table,
            registro_id=instance.pk,
            accion=accion,
            datos_antes=datos_antes,
            datos_despues=datos_despues,
            ip=ctx["ip"],
        )
    except Exception:
        logger.exception(
            "Bitácora: error registrando %s sobre %s pk=%s", accion, label, instance.pk
        )


def _post_save_handler(sender, instance, created, **kwargs):
    if not _esta_auditado(sender):
        return
    if not created and _es_update_de_ruido(kwargs):
        return  # save(update_fields=['last_login']) y otros campos automáticos
    label = _modelo_label(sender)
    datos_despues = _serializar_instance(instance)
    if created:
        _registrar_bitacora_accion(sender, instance, "CREATE", None, datos_despues)
    else:
        datos_antes = _snapshots_dict().pop((label, instance.pk), None)
        _registrar_bitacora_accion(sender, instance, "UPDATE", datos_antes, datos_despues)


def _post_delete_handler(sender, instance, **kwargs):
    if not _esta_auditado(sender):
        return
    datos_antes = _serializar_instance(instance)
    _registrar_bitacora_accion(sender, instance, "DELETE", datos_antes, None)


# ---------------------------------------------------------------------------
# Conexión de signals (llamado desde SeguridadConfig.ready())
# ---------------------------------------------------------------------------


def registrar_signals() -> None:
    """Conecta los signals globales. Los handlers filtran internamente por registry,
    así no hace falta conectar un signal por modelo.
    """
    pre_save.connect(_pre_save_handler, dispatch_uid="bitacora_pre_save")
    post_save.connect(_post_save_handler, dispatch_uid="bitacora_post_save")
    post_delete.connect(_post_delete_handler, dispatch_uid="bitacora_post_delete")
