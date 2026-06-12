"""Tests del service de MFA — épica 1.6-B.

Cobertura:
  - Cifrado/descifrado Fernet del secret TOTP (roundtrip + InvalidToken).
  - Generación y verificación TOTP (pyotp).
  - Códigos de respaldo: generación, hash, consumo (incluyendo normalización de
    formato), rechazo de código ya consumido.
  - OTP por correo: envío + cache + verificación + invalidación tras uso +
    cooldown de reenvío.
  - Rate-limit del SegundoFactor: bloqueo automático, reset, ventana de espera.
  - Helper `usuario_requiere_mfa` (SF activo / TipoUsuario.requiere_mfa /
    Parametro MFA_REQUIRED).
"""

from __future__ import annotations

from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

import pyotp
import pytest
from cryptography.fernet import InvalidToken

from apps.accounts.services.mfa import (
    CACHE_KEY_EMAIL_OTP_HASH,
    CACHE_KEY_EMAIL_OTP_SENT_AT,
    cifrar_secret,
    consumir_codigo_backup,
    descifrar_secret,
    enviar_codigo_email,
    generar_codigos_backup,
    generar_secret_totp,
    hashear_codigos_backup,
    mfa_esta_bloqueado,
    obtener_segundo_factor,
    registrar_intento_mfa_fallido,
    reset_intentos_mfa,
    segundos_para_reenvio_email,
    usuario_requiere_mfa,
    verificar_codigo_email,
    verificar_totp,
)
from apps.accounts.tests.factories import TipoUsuarioFactory, UsuarioFactory
from apps.seguridad.models import Parametro, SegundoFactor


def _crear_sf(usuario, **overrides) -> SegundoFactor:
    defaults = {
        "tipo": SegundoFactor.Tipo.TOTP,
        "secret_cifrado": cifrar_secret(generar_secret_totp()),
        "activo": True,
        "codigos_backup": None,
    }
    defaults.update(overrides)
    return SegundoFactor.objects.create(usuario=usuario, **defaults)


def _set_parametro(clave: str, valor: str, tipo: str = "int", categoria: str = "mfa") -> None:
    Parametro.objects.update_or_create(
        clave=clave,
        defaults={
            "nombre": clave,
            "valor": valor,
            "tipo_dato": tipo,
            "categoria": categoria,
            "activo": True,
        },
    )


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


# ---------------------------------------------------------------------------
# Cifrado Fernet
# ---------------------------------------------------------------------------


class TestCifrado:
    def test_cifrar_descifrar_roundtrip(self):
        plain = "JBSWY3DPEHPK3PXP"
        cifrado = cifrar_secret(plain)
        assert cifrado != plain
        assert descifrar_secret(cifrado) == plain

    def test_descifrar_token_invalido_lanza(self):
        with pytest.raises(InvalidToken):
            descifrar_secret("no-es-un-token-fernet-valido")


# ---------------------------------------------------------------------------
# TOTP
# ---------------------------------------------------------------------------


class TestTOTP:
    def test_secret_es_base32_de_32_chars(self):
        secret = generar_secret_totp()
        assert len(secret) == 32
        assert set(secret) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567")

    def test_verifica_codigo_actual(self):
        secret = generar_secret_totp()
        codigo = pyotp.TOTP(secret).now()
        assert verificar_totp(secret, codigo) is True

    def test_rechaza_codigo_aleatorio(self):
        secret = generar_secret_totp()
        assert verificar_totp(secret, "000000") is False

    def test_rechaza_codigo_no_numerico(self):
        secret = generar_secret_totp()
        assert verificar_totp(secret, "abcdef") is False

    def test_codigo_vacio_no_explota(self):
        secret = generar_secret_totp()
        assert verificar_totp(secret, "") is False


# ---------------------------------------------------------------------------
# Códigos de respaldo
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestCodigosBackup:
    def test_genera_n_codigos_con_formato_xxxx_xxxx(self):
        codigos = generar_codigos_backup(8)
        assert len(codigos) == 8
        for c in codigos:
            assert len(c) == 9
            assert c[4] == "-"
            assert c.replace("-", "").isalnum()

    def test_codigos_son_unicos(self):
        codigos = generar_codigos_backup(20)
        assert len(set(codigos)) == 20

    def test_consumir_codigo_valido_lo_elimina(self):
        u = UsuarioFactory()
        codigos_plain = generar_codigos_backup(5)
        sf = _crear_sf(u, codigos_backup=hashear_codigos_backup(codigos_plain))
        assert consumir_codigo_backup(sf, codigos_plain[0]) is True
        sf.refresh_from_db()
        assert len(sf.codigos_backup) == 4

    def test_codigo_consumido_no_funciona_otra_vez(self):
        u = UsuarioFactory()
        codigos_plain = generar_codigos_backup(3)
        sf = _crear_sf(u, codigos_backup=hashear_codigos_backup(codigos_plain))
        consumir_codigo_backup(sf, codigos_plain[0])
        assert consumir_codigo_backup(sf, codigos_plain[0]) is False

    def test_codigo_invalido_no_modifica_lista(self):
        u = UsuarioFactory()
        codigos_plain = generar_codigos_backup(3)
        sf = _crear_sf(u, codigos_backup=hashear_codigos_backup(codigos_plain))
        assert consumir_codigo_backup(sf, "AAAA-BBBB") is False
        sf.refresh_from_db()
        assert len(sf.codigos_backup) == 3

    def test_acepta_distintos_formatos_del_usuario(self):
        u = UsuarioFactory()
        codigos_plain = generar_codigos_backup(3)
        sf = _crear_sf(u, codigos_backup=hashear_codigos_backup(codigos_plain))
        # mismo código con espacios y minúsculas
        c = codigos_plain[0]
        variante = f"{c[:4].lower()} {c[5:].lower()}"
        assert consumir_codigo_backup(sf, variante) is True

    def test_sf_sin_codigos_devuelve_false(self):
        u = UsuarioFactory()
        sf = _crear_sf(u, codigos_backup=None)
        assert consumir_codigo_backup(sf, "ABCD-EFGH") is False


# ---------------------------------------------------------------------------
# OTP por correo electrónico
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestOtpEmail:
    def test_envio_genera_correo_y_cache(self, mailoutbox):
        u = UsuarioFactory(email="test_otp@oos.mx")
        assert enviar_codigo_email(u) is True
        assert len(mailoutbox) == 1
        assert "OOS Sistemas" in mailoutbox[0].subject
        assert cache.get(CACHE_KEY_EMAIL_OTP_HASH.format(user_id=u.pk)) is not None
        assert cache.get(CACHE_KEY_EMAIL_OTP_SENT_AT.format(user_id=u.pk)) is not None

    def test_envio_sin_email_devuelve_false(self, mailoutbox):
        u = UsuarioFactory(email="")
        assert enviar_codigo_email(u) is False
        assert len(mailoutbox) == 0

    def test_verificar_codigo_correcto(self, mailoutbox):
        u = UsuarioFactory(email="ok@oos.mx")
        enviar_codigo_email(u)
        # El código real está en el cuerpo del correo (texto plano).
        cuerpo = mailoutbox[0].body
        codigo = next(line.strip() for line in cuerpo.splitlines() if line.strip().isdigit())
        assert verificar_codigo_email(u, codigo) is True

    def test_codigo_consumido_no_se_puede_reusar(self, mailoutbox):
        u = UsuarioFactory(email="reuse@oos.mx")
        enviar_codigo_email(u)
        cuerpo = mailoutbox[0].body
        codigo = next(line.strip() for line in cuerpo.splitlines() if line.strip().isdigit())
        assert verificar_codigo_email(u, codigo) is True
        assert verificar_codigo_email(u, codigo) is False

    def test_codigo_invalido_no_consume(self, mailoutbox):
        u = UsuarioFactory(email="bad@oos.mx")
        enviar_codigo_email(u)
        assert verificar_codigo_email(u, "999999") is False
        # El código original debe seguir vigente.
        cuerpo = mailoutbox[0].body
        codigo = next(line.strip() for line in cuerpo.splitlines() if line.strip().isdigit())
        assert verificar_codigo_email(u, codigo) is True

    def test_sin_envio_previo_no_acepta(self):
        u = UsuarioFactory()
        assert verificar_codigo_email(u, "123456") is False

    def test_cooldown_de_reenvio(self):
        _set_parametro("MFA_EMAIL_OTP_RESEND_SEC", "30")
        u = UsuarioFactory(email="cool@oos.mx")
        enviar_codigo_email(u)
        restantes = segundos_para_reenvio_email(u)
        assert 0 < restantes <= 30

    def test_cooldown_cero_si_no_hay_envio(self):
        u = UsuarioFactory()
        assert segundos_para_reenvio_email(u) == 0


# ---------------------------------------------------------------------------
# Rate-limit del SegundoFactor
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestRateLimitMfa:
    def test_sin_intentos_no_bloqueado(self):
        u = UsuarioFactory()
        sf = _crear_sf(u)
        assert mfa_esta_bloqueado(sf) is False

    def test_intentos_acumulan(self):
        _set_parametro("MFA_MAX_FAILED_ATTEMPTS", "5")
        u = UsuarioFactory()
        sf = _crear_sf(u)
        for esperado in (4, 3, 2, 1):
            bloqueado, restantes = registrar_intento_mfa_fallido(sf)
            assert bloqueado is False
            assert restantes == esperado
        sf.refresh_from_db()
        assert sf.contador_fallidos == 4

    def test_intento_final_bloquea(self):
        _set_parametro("MFA_MAX_FAILED_ATTEMPTS", "3")
        _set_parametro("MFA_LOCKOUT_DURATION_MIN", "15")
        u = UsuarioFactory()
        sf = _crear_sf(u)
        for _ in range(2):
            registrar_intento_mfa_fallido(sf)
        bloqueado, restantes = registrar_intento_mfa_fallido(sf)
        assert bloqueado is True
        assert restantes == 0
        sf.refresh_from_db()
        assert sf.contador_fallidos == 0
        assert sf.bloqueado_hasta is not None

    def test_reset_intentos_marca_verificacion_exitosa(self):
        u = UsuarioFactory()
        sf = _crear_sf(
            u,
            contador_fallidos=3,
            bloqueado_hasta=timezone.now() + timedelta(minutes=10),
        )
        reset_intentos_mfa(sf)
        sf.refresh_from_db()
        assert sf.contador_fallidos == 0
        assert sf.bloqueado_hasta is None
        assert sf.ultima_verificacion_exitosa is not None

    def test_bloqueo_expira(self):
        u = UsuarioFactory()
        sf = _crear_sf(u, bloqueado_hasta=timezone.now() - timedelta(minutes=1))
        assert mfa_esta_bloqueado(sf) is False


# ---------------------------------------------------------------------------
# usuario_requiere_mfa
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestUsuarioRequiereMfa:
    def test_sin_sf_ni_tipo_devuelve_false(self):
        tipo = TipoUsuarioFactory(clave="SIN_MFA", requiere_mfa=False)
        u = UsuarioFactory(tipo_usuario=tipo)
        _set_parametro("MFA_REQUIRED", "false", tipo="bool")
        assert usuario_requiere_mfa(u) is False

    def test_sf_activo_devuelve_true(self):
        u = UsuarioFactory()
        _crear_sf(u, activo=True)
        assert usuario_requiere_mfa(u) is True

    def test_tipo_usuario_lo_exige(self):
        tipo = TipoUsuarioFactory(clave="ADMIN_MFA", requiere_mfa=True)
        u = UsuarioFactory(tipo_usuario=tipo)
        # Sin SegundoFactor todavía: el view redirigirá a enrolamiento.
        assert usuario_requiere_mfa(u) is True

    def test_parametro_global_lo_exige(self):
        tipo = TipoUsuarioFactory(clave="EMPL_SIN_MFA", requiere_mfa=False)
        u = UsuarioFactory(tipo_usuario=tipo)
        _set_parametro("MFA_REQUIRED", "true", tipo="bool")
        assert usuario_requiere_mfa(u) is True


@pytest.mark.django_db
class TestObtenerSegundoFactor:
    def test_devuelve_sf_existente(self):
        u = UsuarioFactory()
        sf = _crear_sf(u)
        assert obtener_segundo_factor(u) == sf

    def test_sin_sf_devuelve_none(self):
        u = UsuarioFactory()
        assert obtener_segundo_factor(u) is None
