"""Tests del backend de Login — épica 1.6.

Cobertura:
  - Helpers de Parametro (MAX_LOGIN_ATTEMPTS, LOCKOUT_DURATION_MIN,
    PASSWORD_EXPIRY_DAYS, PASSWORD_HISTORY_SIZE) con fallback a default.
  - `services/login.py`: bloqueo por intentos fallidos, reset y caducidad.
  - `HistoryReuseValidator`: rechazo de password reusado dentro de la ventana.
  - Escritura en HistorialPassword desde activar/restablecer.
"""

from __future__ import annotations

from datetime import timedelta

from django.contrib.auth.hashers import make_password
from django.core.exceptions import ValidationError
from django.utils import timezone

import pytest

from apps.accounts.password_validators import HistoryReuseValidator
from apps.accounts.services.login import (
    password_caducado,
    registrar_intento_fallido,
    reset_intentos,
    usuario_esta_bloqueado,
)
from apps.accounts.tests.factories import TipoUsuarioFactory, UsuarioFactory
from apps.seguridad.models import HistorialPassword, Parametro
from apps.seguridad.parametros import (
    get_lockout_duration_min,
    get_max_login_attempts,
    get_password_expiry_days,
    get_password_history_size,
)


def _set_parametro(clave: str, valor: str) -> None:
    Parametro.objects.update_or_create(
        clave=clave,
        defaults={
            "nombre": clave,
            "valor": valor,
            "tipo_dato": "int",
            "categoria": "login",
            "activo": True,
        },
    )


# ---------------------------------------------------------------------------
# Helpers de Parametro
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestParametrosHelpers:
    def test_defaults_cuando_no_existe_parametro(self):
        assert get_max_login_attempts() == 5
        assert get_lockout_duration_min() == 15
        assert get_password_expiry_days() == 90
        assert get_password_history_size() == 5

    def test_lee_valor_de_bd(self):
        _set_parametro("MAX_LOGIN_ATTEMPTS", "3")
        _set_parametro("LOCKOUT_DURATION_MIN", "30")
        _set_parametro("PASSWORD_EXPIRY_DAYS", "60")
        _set_parametro("PASSWORD_HISTORY_SIZE", "10")
        assert get_max_login_attempts() == 3
        assert get_lockout_duration_min() == 30
        assert get_password_expiry_days() == 60
        assert get_password_history_size() == 10

    def test_valor_invalido_cae_a_default(self):
        _set_parametro("MAX_LOGIN_ATTEMPTS", "no-es-numero")
        assert get_max_login_attempts() == 5

    def test_parametro_inactivo_cae_a_default(self):
        Parametro.objects.create(
            clave="MAX_LOGIN_ATTEMPTS",
            nombre="MAX_LOGIN_ATTEMPTS",
            valor="3",
            tipo_dato="int",
            categoria="login",
            activo=False,
        )
        assert get_max_login_attempts() == 5


# ---------------------------------------------------------------------------
# services.login — bloqueo por intentos
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestBloqueoIntentos:
    def test_usuario_nuevo_no_esta_bloqueado(self):
        u = UsuarioFactory()
        assert usuario_esta_bloqueado(u) is False

    def test_intentos_acumulan_sin_bloquear(self):
        _set_parametro("MAX_LOGIN_ATTEMPTS", "5")
        u = UsuarioFactory()
        for esperado_restantes in (4, 3, 2, 1):
            bloqueado, restantes = registrar_intento_fallido(u)
            assert bloqueado is False
            assert restantes == esperado_restantes
        u.refresh_from_db()
        assert u.intentos_fallidos == 4
        assert u.bloqueado_hasta is None
        assert u.fecha_ultimo_intento_fallido is not None

    def test_quinto_intento_bloquea(self):
        _set_parametro("MAX_LOGIN_ATTEMPTS", "5")
        _set_parametro("LOCKOUT_DURATION_MIN", "15")
        u = UsuarioFactory()
        for _ in range(4):
            registrar_intento_fallido(u)
        bloqueado, restantes = registrar_intento_fallido(u)
        assert bloqueado is True
        assert restantes == 0
        u.refresh_from_db()
        assert u.intentos_fallidos == 0  # se reinicia al bloquear
        assert u.bloqueado_hasta is not None
        ventana = u.bloqueado_hasta - timezone.now()
        assert timedelta(minutes=14) < ventana <= timedelta(minutes=15)

    def test_reset_intentos_limpia_contador_bloqueo_y_timestamp(self):
        u = UsuarioFactory(
            intentos_fallidos=3,
            bloqueado_hasta=timezone.now() + timedelta(minutes=10),
            fecha_ultimo_intento_fallido=timezone.now() - timedelta(hours=2),
        )
        reset_intentos(u)
        u.refresh_from_db()
        assert u.intentos_fallidos == 0
        assert u.bloqueado_hasta is None
        assert u.fecha_ultimo_intento_fallido is None

    def test_bloqueo_expira_natural(self):
        u = UsuarioFactory(bloqueado_hasta=timezone.now() - timedelta(minutes=1))
        assert usuario_esta_bloqueado(u) is False

    def test_ventana_24h_resetea_contador(self):
        """Si el último fallo fue hace más de 24h, el siguiente intento parte de 1."""
        _set_parametro("INTENTOS_FALLIDOS_RESET_HORAS", "24")
        u = UsuarioFactory(
            intentos_fallidos=3,
            fecha_ultimo_intento_fallido=timezone.now() - timedelta(hours=25),
        )
        bloqueado, restantes = registrar_intento_fallido(u)
        assert bloqueado is False
        u.refresh_from_db()
        assert u.intentos_fallidos == 1
        assert restantes == 4

    def test_dentro_ventana_24h_sigue_sumando(self):
        _set_parametro("INTENTOS_FALLIDOS_RESET_HORAS", "24")
        u = UsuarioFactory(
            intentos_fallidos=3,
            fecha_ultimo_intento_fallido=timezone.now() - timedelta(hours=12),
        )
        bloqueado, restantes = registrar_intento_fallido(u)
        assert bloqueado is False
        u.refresh_from_db()
        assert u.intentos_fallidos == 4
        assert restantes == 1

    def test_ventana_cero_desactiva_reset_por_tiempo(self):
        _set_parametro("INTENTOS_FALLIDOS_RESET_HORAS", "0")
        u = UsuarioFactory(
            intentos_fallidos=3,
            fecha_ultimo_intento_fallido=timezone.now() - timedelta(days=365),
        )
        registrar_intento_fallido(u)
        u.refresh_from_db()
        assert u.intentos_fallidos == 4  # sigue sumando aunque pasó >1 año


# ---------------------------------------------------------------------------
# services.login — caducidad de password
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestCaducidadPassword:
    def test_sin_fecha_cambio_no_caducado(self):
        u = UsuarioFactory(fecha_ultimo_cambio_password=None)
        assert password_caducado(u) is False

    def test_tipo_usuario_gana_sobre_global(self):
        tipo = TipoUsuarioFactory(clave="TIPO_30", dias_caducidad_password=30)
        u = UsuarioFactory(
            tipo_usuario=tipo,
            fecha_ultimo_cambio_password=timezone.now() - timedelta(days=31),
        )
        _set_parametro("PASSWORD_EXPIRY_DAYS", "365")  # global laxo
        assert password_caducado(u) is True

    def test_global_aplica_cuando_tipo_es_none(self):
        tipo = TipoUsuarioFactory(clave="TIPO_NONE", dias_caducidad_password=None)
        u = UsuarioFactory(
            tipo_usuario=tipo,
            fecha_ultimo_cambio_password=timezone.now() - timedelta(days=100),
        )
        _set_parametro("PASSWORD_EXPIRY_DAYS", "90")
        assert password_caducado(u) is True

    def test_tipo_usuario_cero_dias_nunca_caduca(self):
        tipo = TipoUsuarioFactory(clave="TIPO_NEVER", dias_caducidad_password=0)
        u = UsuarioFactory(
            tipo_usuario=tipo,
            fecha_ultimo_cambio_password=timezone.now() - timedelta(days=10000),
        )
        assert password_caducado(u) is False

    def test_global_cero_y_tipo_none_nunca_caduca(self):
        tipo = TipoUsuarioFactory(clave="TIPO_NULL_GLOBAL_OFF", dias_caducidad_password=None)
        u = UsuarioFactory(
            tipo_usuario=tipo,
            fecha_ultimo_cambio_password=timezone.now() - timedelta(days=10000),
        )
        _set_parametro("PASSWORD_EXPIRY_DAYS", "0")
        assert password_caducado(u) is False

    def test_password_dentro_de_vigencia(self):
        tipo = TipoUsuarioFactory(clave="TIPO_VIGENTE", dias_caducidad_password=90)
        u = UsuarioFactory(
            tipo_usuario=tipo,
            fecha_ultimo_cambio_password=timezone.now() - timedelta(days=30),
        )
        assert password_caducado(u) is False


# ---------------------------------------------------------------------------
# HistoryReuseValidator
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestHistoryReuseValidator:
    def test_sin_historial_pasa(self):
        u = UsuarioFactory()
        HistoryReuseValidator().validate("CualquierPwd1!", user=u)

    def test_password_reusado_rechaza(self):
        _set_parametro("PASSWORD_HISTORY_SIZE", "5")
        u = UsuarioFactory()
        HistorialPassword.objects.create(
            usuario=u,
            password_hash=make_password("PwdVieja1!"),
            motivo_cambio=HistorialPassword.Motivo.ADMIN_RESET,
        )
        with pytest.raises(ValidationError) as exc:
            HistoryReuseValidator().validate("PwdVieja1!", user=u)
        assert exc.value.error_list[0].code == "password_reusado"

    def test_password_distinto_pasa(self):
        u = UsuarioFactory()
        HistorialPassword.objects.create(
            usuario=u,
            password_hash=make_password("PwdVieja1!"),
            motivo_cambio=HistorialPassword.Motivo.ADMIN_RESET,
        )
        HistoryReuseValidator().validate("PwdNueva2@", user=u)

    def test_solo_compara_ventana_configurada(self):
        """Si PASSWORD_HISTORY_SIZE=2 y reusas el hash #3 (más viejo), pasa."""
        _set_parametro("PASSWORD_HISTORY_SIZE", "2")
        u = UsuarioFactory()
        # 3 hashes: hace 3, 2, 1 días respectivamente.
        for i, raw in enumerate(["Antigua1!", "Media2@", "Reciente3#"]):
            hp = HistorialPassword.objects.create(
                usuario=u,
                password_hash=make_password(raw),
                motivo_cambio=HistorialPassword.Motivo.ADMIN_RESET,
            )
            HistorialPassword.objects.filter(pk=hp.pk).update(
                fecha_cambio=timezone.now() - timedelta(days=3 - i)
            )
        # "Antigua1!" ya quedó fuera de la ventana de 2 → debe pasar.
        HistoryReuseValidator().validate("Antigua1!", user=u)
        # "Reciente3#" está dentro de la ventana → debe rechazar.
        with pytest.raises(ValidationError):
            HistoryReuseValidator().validate("Reciente3#", user=u)

    def test_size_cero_desactiva_validator(self):
        _set_parametro("PASSWORD_HISTORY_SIZE", "0")
        u = UsuarioFactory()
        HistorialPassword.objects.create(
            usuario=u,
            password_hash=make_password("PwdVieja1!"),
            motivo_cambio=HistorialPassword.Motivo.ADMIN_RESET,
        )
        HistoryReuseValidator().validate("PwdVieja1!", user=u)

    def test_user_none_no_falla(self):
        HistoryReuseValidator().validate("Cualquiera1!", user=None)

    def test_pwd_actual_rechaza_sin_historial(self):
        """Cubre el gap detectado en validación visual: tabla HistorialPassword
        vacía pero el usuario intenta reusar su pwd actual."""
        u = UsuarioFactory()
        u.set_password("MiPwdActual1!")
        u.save()
        with pytest.raises(ValidationError) as exc:
            HistoryReuseValidator().validate("MiPwdActual1!", user=u)
        assert exc.value.error_list[0].code == "password_reusado"
        assert "actual" in str(exc.value.error_list[0].message).lower()

    def test_pwd_actual_distinta_pasa(self):
        u = UsuarioFactory()
        u.set_password("MiPwdActual1!")
        u.save()
        HistoryReuseValidator().validate("PwdDistinta2@", user=u)

    def test_pwd_actual_unusable_no_rompe(self):
        """Usuario con set_unusable_password (típico de cuenta recién creada
        pre-activación) no debe causar match falso."""
        u = UsuarioFactory()
        u.set_unusable_password()
        u.save()
        HistoryReuseValidator().validate("Cualquiera1!", user=u)


# ---------------------------------------------------------------------------
# Escritura en HistorialPassword desde activar/restablecer
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestEscrituraHistorial:
    def test_activacion_registra_motivo_voluntario(self, client):
        from apps.accounts.services.email import MOTIVO_ACTIVACION, _construir_url

        u = UsuarioFactory(estado="pending", email="test_act@oos.mx")
        url = _construir_url(u, MOTIVO_ACTIVACION)
        path = url.replace("http://localhost:8000", "").replace("http://testserver", "")

        response = client.post(
            path,
            {"password": "Aa1!" + "x" * 8, "password_confirmacion": "Aa1!" + "x" * 8},
        )
        assert response.status_code in (302, 200), response.content
        u.refresh_from_db()
        assert u.estado == "active"
        hp = HistorialPassword.objects.filter(usuario=u).first()
        assert hp is not None
        assert hp.motivo_cambio == HistorialPassword.Motivo.USUARIO_VOLUNTARIO

    def test_restablecer_registra_motivo_admin_reset(self, client):
        from apps.accounts.services.email import MOTIVO_RESTABLECIMIENTO, _construir_url

        u = UsuarioFactory(
            estado="active",
            email="test_rest@oos.mx",
            fecha_ultimo_cambio_password=timezone.now() - timedelta(days=10),
        )
        u.set_password("PasswordViejo1!")
        u.save()
        url = _construir_url(u, MOTIVO_RESTABLECIMIENTO)
        path = url.replace("http://localhost:8000", "").replace("http://testserver", "")

        response = client.post(
            path,
            {"password": "Aa1!" + "y" * 8, "password_confirmacion": "Aa1!" + "y" * 8},
        )
        assert response.status_code in (302, 200), response.content
        hp = HistorialPassword.objects.filter(usuario=u).first()
        assert hp is not None
        assert hp.motivo_cambio == HistorialPassword.Motivo.ADMIN_RESET
