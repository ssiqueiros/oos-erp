"""Tests de la view /usuarios/verificar-mfa/ y de la integración con login_view.

Cubre la épica 1.6-B:
  - Login con SegundoFactor activo redirige a /usuarios/verificar-mfa/ y guarda
    la sesión pendiente; sin él, sigue el flujo directo.
  - Acceso a /verificar-mfa/ sin sesión pendiente → redirect a login.
  - GET muestra los tres tabs disponibles según métodos del usuario.
  - POST TOTP correcto → auth_login, redirect al next, limpia sesión, marca
    `ultima_verificacion_exitosa`.
  - POST TOTP incorrecto → mensaje con restantes, suma a contador_fallidos.
  - Tras N fallos, bloqueo automático con mensaje específico.
  - Email OTP: GET envía el primer código; POST verifica; reenvío respeta
    cooldown.
  - Backup: consume el código y lo elimina del JSON.
  - Sesión `mfa_pendiente_enrolar` se setea si el usuario debe enrolarse y no
    tiene SF (hasta que 1.6-C exista, igual deja entrar).
"""

from __future__ import annotations

from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

import pyotp
import pytest

from apps.accounts.services.mfa import (
    cifrar_secret,
    generar_codigos_backup,
    generar_secret_totp,
    hashear_codigos_backup,
)
from apps.accounts.tests.factories import TipoUsuarioFactory, UsuarioFactory
from apps.accounts.views import (
    SESSION_KEY_MFA_NEXT,
    SESSION_KEY_MFA_RECORDARME,
    SESSION_KEY_MFA_USUARIO,
)
from apps.seguridad.models import Parametro, SegundoFactor

LOGIN_URL = "/usuarios/login/"
VERIFICAR_MFA_URL = "/usuarios/verificar-mfa/"
PWD_VALIDA = "ContraseñaSegura1!"


def _usuario_con_pwd(**extra):
    u = UsuarioFactory(estado="active", **extra)
    u.set_password(PWD_VALIDA)
    u.fecha_ultimo_cambio_password = timezone.now()
    u.save()
    return u


def _crear_sf(usuario, secret_plain=None, codigos_plain=None, **overrides):
    secret_plain = secret_plain or generar_secret_totp()
    defaults = {
        "tipo": SegundoFactor.Tipo.TOTP,
        "secret_cifrado": cifrar_secret(secret_plain),
        "activo": True,
        "codigos_backup": hashear_codigos_backup(codigos_plain) if codigos_plain else None,
    }
    defaults.update(overrides)
    sf = SegundoFactor.objects.create(usuario=usuario, **defaults)
    sf._secret_plain = secret_plain  # útil para tests
    return sf


def _set_parametro(clave, valor, tipo="int", categoria="mfa"):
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
# Integración con login_view
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestLoginRedirigeAMfa:
    def test_login_sin_sf_va_directo_a_dashboard(self, client):
        u = _usuario_con_pwd()
        response = client.post(LOGIN_URL, {"username": u.username, "password": PWD_VALIDA})
        assert response.status_code == 302
        assert response.url == "/"

    def test_login_con_sf_activo_redirige_a_verificar(self, client):
        u = _usuario_con_pwd()
        _crear_sf(u, activo=True)
        response = client.post(
            LOGIN_URL,
            {"username": u.username, "password": PWD_VALIDA, "next": "/seguridad/"},
        )
        assert response.status_code == 302
        assert response.url == VERIFICAR_MFA_URL
        assert client.session.get(SESSION_KEY_MFA_USUARIO) == u.id
        assert client.session.get(SESSION_KEY_MFA_NEXT) == "/seguridad/"

    def test_login_con_sf_inactivo_entra_directo(self, client):
        u = _usuario_con_pwd()
        _crear_sf(u, activo=False)
        response = client.post(LOGIN_URL, {"username": u.username, "password": PWD_VALIDA})
        assert response.status_code == 302
        assert response.url == "/"

    def test_tipo_requiere_mfa_sin_sf_redirige_a_enrolar(self, client):
        """Tras la épica 1.6-C, el usuario que debe MFA sin SF activo va a
        /usuarios/enrolar-mfa/ en lugar de entrar al dashboard."""
        tipo = TipoUsuarioFactory(clave="ADMIN_MFA", requiere_mfa=True)
        u = _usuario_con_pwd(tipo_usuario=tipo)
        response = client.post(LOGIN_URL, {"username": u.username, "password": PWD_VALIDA})
        assert response.status_code == 302
        assert response.url == "/usuarios/enrolar-mfa/"


# ---------------------------------------------------------------------------
# /usuarios/verificar-mfa/ — acceso
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestVerificarMfaAcceso:
    def test_sin_sesion_redirige_a_login(self, client):
        response = client.get(VERIFICAR_MFA_URL)
        assert response.status_code == 302
        assert response.url == LOGIN_URL

    def test_sesion_con_usuario_inexistente_limpia_y_redirige(self, client):
        session = client.session
        session[SESSION_KEY_MFA_USUARIO] = 99999
        session.save()
        response = client.get(VERIFICAR_MFA_URL)
        assert response.status_code == 302
        assert response.url == LOGIN_URL
        assert SESSION_KEY_MFA_USUARIO not in client.session

    def test_sesion_sin_sf_activo_redirige_a_login(self, client):
        u = _usuario_con_pwd()
        _crear_sf(u, activo=False)
        session = client.session
        session[SESSION_KEY_MFA_USUARIO] = u.id
        session.save()
        response = client.get(VERIFICAR_MFA_URL)
        assert response.status_code == 302
        assert response.url == LOGIN_URL


# ---------------------------------------------------------------------------
# /usuarios/verificar-mfa/ — TOTP
# ---------------------------------------------------------------------------


def _sesion_mfa(client, usuario, next_url="/", recordarme=False):
    session = client.session
    session[SESSION_KEY_MFA_USUARIO] = usuario.id
    session[SESSION_KEY_MFA_NEXT] = next_url
    session[SESSION_KEY_MFA_RECORDARME] = recordarme
    session.save()


@pytest.mark.django_db
class TestVerificarMfaTOTP:
    def test_get_renderiza_form_y_tabs(self, client):
        u = _usuario_con_pwd()
        _crear_sf(u)
        _sesion_mfa(client, u)
        response = client.get(VERIFICAR_MFA_URL)
        assert response.status_code == 200
        # Aplicación + correo (porque el usuario tiene email)
        assert b"Aplicaci" in response.content
        assert b"Correo" in response.content

    def test_post_totp_correcto_loguea_y_redirige(self, client):
        u = _usuario_con_pwd()
        sf = _crear_sf(u)
        _sesion_mfa(client, u, next_url="/seguridad/")
        codigo = pyotp.TOTP(sf._secret_plain).now()
        response = client.post(
            VERIFICAR_MFA_URL, {"metodo": "app", "codigo": codigo, "accion": "verificar"}
        )
        assert response.status_code == 302
        assert response.url == "/seguridad/"
        assert "_auth_user_id" in client.session
        # Sesión MFA limpia
        assert SESSION_KEY_MFA_USUARIO not in client.session
        sf.refresh_from_db()
        assert sf.ultima_verificacion_exitosa is not None

    def test_post_totp_incorrecto_suma_intento(self, client):
        _set_parametro("MFA_MAX_FAILED_ATTEMPTS", "5")
        u = _usuario_con_pwd()
        sf = _crear_sf(u)
        _sesion_mfa(client, u)
        response = client.post(
            VERIFICAR_MFA_URL, {"metodo": "app", "codigo": "000000", "accion": "verificar"}
        )
        assert response.status_code == 200
        assert b"intentos" in response.content
        sf.refresh_from_db()
        assert sf.contador_fallidos == 1

    def test_post_totp_ultimo_intento(self, client):
        _set_parametro("MFA_MAX_FAILED_ATTEMPTS", "3")
        u = _usuario_con_pwd()
        _crear_sf(u, contador_fallidos=1)
        _sesion_mfa(client, u)
        response = client.post(
            VERIFICAR_MFA_URL, {"metodo": "app", "codigo": "000000", "accion": "verificar"}
        )
        assert response.status_code == 200
        assert "último intento".encode("utf-8") in response.content

    def test_n_fallos_consecutivos_bloquean(self, client):
        _set_parametro("MFA_MAX_FAILED_ATTEMPTS", "2")
        _set_parametro("MFA_LOCKOUT_DURATION_MIN", "10")
        u = _usuario_con_pwd()
        sf = _crear_sf(u, contador_fallidos=1)
        _sesion_mfa(client, u)
        response = client.post(
            VERIFICAR_MFA_URL, {"metodo": "app", "codigo": "000000", "accion": "verificar"}
        )
        assert response.status_code == 200
        assert b"bloqueada" in response.content.lower()
        sf.refresh_from_db()
        assert sf.bloqueado_hasta is not None

    def test_bloqueado_no_intenta_verificar(self, client):
        u = _usuario_con_pwd()
        sf = _crear_sf(u, bloqueado_hasta=timezone.now() + timedelta(minutes=5))
        codigo_real = pyotp.TOTP(sf._secret_plain).now()
        _sesion_mfa(client, u)
        response = client.post(
            VERIFICAR_MFA_URL, {"metodo": "app", "codigo": codigo_real, "accion": "verificar"}
        )
        # Aun con código correcto, no entra mientras esté bloqueado.
        assert response.status_code == 200
        assert b"bloqueada" in response.content.lower()
        assert "_auth_user_id" not in client.session


# ---------------------------------------------------------------------------
# /usuarios/verificar-mfa/ — OTP por correo
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestVerificarMfaEmail:
    def test_get_email_envia_codigo_inicial(self, client, mailoutbox):
        u = _usuario_con_pwd()
        _crear_sf(u)
        _sesion_mfa(client, u)
        response = client.get(VERIFICAR_MFA_URL + "?metodo=email")
        assert response.status_code == 200
        assert len(mailoutbox) == 1

    def test_post_email_correcto_loguea(self, client, mailoutbox):
        u = _usuario_con_pwd()
        _crear_sf(u)
        _sesion_mfa(client, u, next_url="/dashboard/")
        client.get(VERIFICAR_MFA_URL + "?metodo=email")
        cuerpo = mailoutbox[0].body
        codigo = next(line.strip() for line in cuerpo.splitlines() if line.strip().isdigit())
        response = client.post(
            VERIFICAR_MFA_URL, {"metodo": "email", "codigo": codigo, "accion": "verificar"}
        )
        assert response.status_code == 302
        assert response.url == "/dashboard/"
        assert "_auth_user_id" in client.session

    def test_reenviar_respeta_cooldown(self, client, mailoutbox):
        _set_parametro("MFA_EMAIL_OTP_RESEND_SEC", "60")
        u = _usuario_con_pwd()
        _crear_sf(u)
        _sesion_mfa(client, u)
        client.get(VERIFICAR_MFA_URL + "?metodo=email")
        assert len(mailoutbox) == 1
        response = client.post(VERIFICAR_MFA_URL, {"metodo": "email", "accion": "reenviar"})
        assert response.status_code == 200
        assert b"Espera" in response.content
        assert len(mailoutbox) == 1  # no se mandó otro correo


# ---------------------------------------------------------------------------
# /usuarios/verificar-mfa/ — Códigos de respaldo
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestVerificarMfaBackup:
    def test_backup_correcto_consume_codigo(self, client):
        u = _usuario_con_pwd()
        codigos = generar_codigos_backup(5)
        sf = _crear_sf(u, codigos_plain=codigos)
        _sesion_mfa(client, u)
        response = client.post(
            VERIFICAR_MFA_URL,
            {"metodo": "backup", "codigo": codigos[0], "accion": "verificar"},
        )
        assert response.status_code == 302
        assert "_auth_user_id" in client.session
        sf.refresh_from_db()
        assert len(sf.codigos_backup) == 4

    def test_backup_invalido_falla(self, client):
        u = _usuario_con_pwd()
        codigos = generar_codigos_backup(3)
        _crear_sf(u, codigos_plain=codigos)
        _sesion_mfa(client, u)
        response = client.post(
            VERIFICAR_MFA_URL,
            {"metodo": "backup", "codigo": "AAAA-BBBB", "accion": "verificar"},
        )
        assert response.status_code == 200
        assert b"Te quedan" in response.content or b"incorrecto" in response.content.lower()
        assert "_auth_user_id" not in client.session

    def test_backup_consumido_no_se_puede_reusar(self, client):
        u = _usuario_con_pwd()
        codigos = generar_codigos_backup(2)
        _crear_sf(u, codigos_plain=codigos)
        _sesion_mfa(client, u)
        # Primer uso correcto
        client.post(
            VERIFICAR_MFA_URL,
            {"metodo": "backup", "codigo": codigos[0], "accion": "verificar"},
        )
        # Cerrar sesión y volver a intentar con el mismo código.
        client.logout()
        _sesion_mfa(client, u)
        response = client.post(
            VERIFICAR_MFA_URL,
            {"metodo": "backup", "codigo": codigos[0], "accion": "verificar"},
        )
        assert response.status_code == 200
        assert "_auth_user_id" not in client.session
