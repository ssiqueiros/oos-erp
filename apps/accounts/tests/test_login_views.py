"""Tests de las vistas públicas de Login, Recuperar contraseña y Password caducado.

Cubre épica 1.6:
  - GET /usuarios/login/ renderiza la pantalla.
  - POST con credenciales válidas → 302 al next.
  - POST con credenciales malas → mensaje genérico, suma 1 a intentos_fallidos.
  - POST con N intentos → bloqueo automático.
  - POST con usuario bloqueado → mensaje específico, sin sumar intentos.
  - POST con estado pending/inactive → mensajes específicos.
  - POST con password caducado → redirect a /password-caducado/.
  - Recordarme False → session.set_expiry(0).
  - Login con next externo es rechazado (cae a LOGIN_REDIRECT_URL).
  - Recuperar contraseña: anti-enumeración (siempre 200 enviado).
  - Password caducado: sin sesión → redirect a login; con sesión, POST exitoso
    redirige al next original con auto-login.
"""

from __future__ import annotations

from datetime import timedelta

from django.utils import timezone

import pytest

from apps.accounts.tests.factories import TipoUsuarioFactory, UsuarioFactory
from apps.accounts.views import SESSION_KEY_PWD_CADUCADO_NEXT, SESSION_KEY_PWD_CADUCADO_USUARIO
from apps.seguridad.models import Parametro

LOGIN_URL = "/usuarios/login/"
RECUPERAR_URL = "/usuarios/recuperar-password/"
PWD_CADUCADO_URL = "/usuarios/password-caducado/"
PWD_VALIDA = "ContraseñaSegura1!"


def _usuario_con_pwd(estado: str = "active", **extra):
    u = UsuarioFactory(estado=estado, **extra)
    u.set_password(PWD_VALIDA)
    u.fecha_ultimo_cambio_password = timezone.now()
    u.save()
    return u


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
# /usuarios/login/
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestLoginView:
    def test_get_renderiza_form(self, client):
        response = client.get(LOGIN_URL)
        assert response.status_code == 200
        assert b"Inicia sesi" in response.content
        assert b"usuario" in response.content.lower()

    def test_usuario_autenticado_redirige(self, client):
        u = _usuario_con_pwd()
        client.force_login(u)
        response = client.get(LOGIN_URL)
        assert response.status_code == 302
        assert response.url == "/"

    def test_post_credenciales_validas_redirige(self, client):
        u = _usuario_con_pwd()
        response = client.post(LOGIN_URL, {"username": u.username, "password": PWD_VALIDA})
        assert response.status_code == 302
        assert response.url == "/"

    def test_post_credenciales_validas_con_next(self, client):
        u = _usuario_con_pwd()
        response = client.post(
            LOGIN_URL,
            {"username": u.username, "password": PWD_VALIDA, "next": "/seguridad/"},
        )
        assert response.status_code == 302
        assert response.url == "/seguridad/"

    def test_post_next_externo_se_ignora(self, client):
        """Anti-open-redirect: next con URL externa cae al default."""
        u = _usuario_con_pwd()
        response = client.post(
            LOGIN_URL,
            {
                "username": u.username,
                "password": PWD_VALIDA,
                "next": "https://malicioso.com/",
            },
        )
        assert response.status_code == 302
        assert response.url == "/"

    def test_recordarme_falso_sesion_efimera(self, client):
        u = _usuario_con_pwd()
        client.post(LOGIN_URL, {"username": u.username, "password": PWD_VALIDA})
        assert client.session.get_expire_at_browser_close() is True

    def test_recordarme_true_sesion_persistente(self, client):
        u = _usuario_con_pwd()
        client.post(
            LOGIN_URL,
            {"username": u.username, "password": PWD_VALIDA, "recordarme": "1"},
        )
        assert client.session.get_expire_at_browser_close() is False

    def test_usuario_inexistente_mensaje_generico(self, client):
        response = client.post(LOGIN_URL, {"username": "no_existe", "password": "Cualquiera1!"})
        assert response.status_code == 200
        assert b"Usuario o contrase" in response.content

    def test_credenciales_invalidas_incrementan_intentos(self, client):
        _set_parametro("MAX_LOGIN_ATTEMPTS", "5")
        u = _usuario_con_pwd()
        client.post(LOGIN_URL, {"username": u.username, "password": "MalPwd1!"})
        u.refresh_from_db()
        assert u.intentos_fallidos == 1

    def test_mensaje_muestra_intentos_restantes_plural(self, client):
        _set_parametro("MAX_LOGIN_ATTEMPTS", "5")
        u = _usuario_con_pwd()
        response = client.post(LOGIN_URL, {"username": u.username, "password": "MalPwd1!"})
        assert response.status_code == 200
        assert "Te quedan 4 intentos".encode("utf-8") in response.content

    def test_mensaje_muestra_ultimo_intento(self, client):
        _set_parametro("MAX_LOGIN_ATTEMPTS", "3")
        u = _usuario_con_pwd(intentos_fallidos=1)
        response = client.post(LOGIN_URL, {"username": u.username, "password": "MalPwd1!"})
        assert response.status_code == 200
        assert "último intento".encode("utf-8") in response.content

    def test_mensaje_usuario_inexistente_no_revela_contador(self, client):
        """Anti-enumeración: username inválido no muestra info de intentos."""
        response = client.post(LOGIN_URL, {"username": "no_existe_xyz", "password": "MalPwd1!"})
        assert response.status_code == 200
        assert b"Te quedan" not in response.content
        assert "último intento".encode("utf-8") not in response.content

    def test_quinto_intento_fallido_bloquea(self, client):
        _set_parametro("MAX_LOGIN_ATTEMPTS", "3")
        _set_parametro("LOCKOUT_DURATION_MIN", "15")
        u = _usuario_con_pwd()
        for _ in range(2):
            client.post(LOGIN_URL, {"username": u.username, "password": "MalPwd1!"})
        response = client.post(LOGIN_URL, {"username": u.username, "password": "MalPwd1!"})
        assert response.status_code == 200
        assert b"bloqueada" in response.content.lower()
        u.refresh_from_db()
        assert u.bloqueado_hasta is not None

    def test_usuario_bloqueado_no_cuenta_intentos(self, client):
        _set_parametro("MAX_LOGIN_ATTEMPTS", "5")
        u = _usuario_con_pwd(
            intentos_fallidos=0,
            bloqueado_hasta=timezone.now() + timedelta(minutes=10),
        )
        response = client.post(LOGIN_URL, {"username": u.username, "password": PWD_VALIDA})
        assert response.status_code == 200
        assert b"bloqueada" in response.content.lower()
        u.refresh_from_db()
        assert u.intentos_fallidos == 0  # no se incrementó

    def test_estado_pending_no_permite_login(self, client):
        u = _usuario_con_pwd(estado="pending")
        response = client.post(LOGIN_URL, {"username": u.username, "password": PWD_VALIDA})
        assert response.status_code == 200
        assert b"activa" in response.content.lower()

    def test_estado_inactive_no_permite_login(self, client):
        u = _usuario_con_pwd(estado="inactive")
        response = client.post(LOGIN_URL, {"username": u.username, "password": PWD_VALIDA})
        assert response.status_code == 200
        assert b"inactiva" in response.content.lower()

    def test_password_caducado_redirige_a_pantalla_caducado(self, client):
        tipo = TipoUsuarioFactory(clave="TIPO_CAD", dias_caducidad_password=30)
        u = _usuario_con_pwd(tipo_usuario=tipo)
        u.fecha_ultimo_cambio_password = timezone.now() - timedelta(days=60)
        u.save()
        response = client.post(
            LOGIN_URL,
            {"username": u.username, "password": PWD_VALIDA, "next": "/seguridad/"},
        )
        assert response.status_code == 302
        assert response.url == PWD_CADUCADO_URL
        # sesión guarda el id y el next
        assert client.session.get(SESSION_KEY_PWD_CADUCADO_USUARIO) == u.id
        assert client.session.get(SESSION_KEY_PWD_CADUCADO_NEXT) == "/seguridad/"

    def test_login_exitoso_resetea_intentos(self, client):
        u = _usuario_con_pwd(intentos_fallidos=2)
        client.post(LOGIN_URL, {"username": u.username, "password": PWD_VALIDA})
        u.refresh_from_db()
        assert u.intentos_fallidos == 0


# ---------------------------------------------------------------------------
# /usuarios/recuperar-password/
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestRecuperarPasswordView:
    def test_get_renderiza_form(self, client):
        response = client.get(RECUPERAR_URL)
        assert response.status_code == 200
        assert b"Recuperar contrase" in response.content

    def test_post_usuario_existente_envia_correo(self, client, mailoutbox):
        u = _usuario_con_pwd(email="rec_test@oos.mx")
        response = client.post(RECUPERAR_URL, {"usuario_o_correo": u.username})
        assert response.status_code == 200
        assert b"Revisa tu correo" in response.content
        assert len(mailoutbox) == 1
        assert u.email in mailoutbox[0].to

    def test_post_usuario_inexistente_misma_respuesta(self, client, mailoutbox):
        """Anti-enumeración: respuesta idéntica sin enviar correo."""
        response = client.post(RECUPERAR_URL, {"usuario_o_correo": "no_existe"})
        assert response.status_code == 200
        assert b"Revisa tu correo" in response.content
        assert len(mailoutbox) == 0

    def test_post_correo_busca_por_email(self, client, mailoutbox):
        _usuario_con_pwd(email="por_correo@oos.mx")
        client.post(RECUPERAR_URL, {"usuario_o_correo": "por_correo@oos.mx"})
        assert len(mailoutbox) == 1

    def test_post_usuario_inactivo_no_envia(self, client, mailoutbox):
        u = _usuario_con_pwd(estado="inactive", email="inact@oos.mx")
        client.post(RECUPERAR_URL, {"usuario_o_correo": u.username})
        assert len(mailoutbox) == 0


# ---------------------------------------------------------------------------
# /usuarios/password-caducado/
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestPasswordCaducadoView:
    def test_sin_sesion_redirige_a_login(self, client):
        response = client.get(PWD_CADUCADO_URL)
        assert response.status_code == 302
        assert response.url == LOGIN_URL

    def test_get_con_sesion_renderiza_form(self, client):
        u = _usuario_con_pwd()
        session = client.session
        session[SESSION_KEY_PWD_CADUCADO_USUARIO] = u.id
        session[SESSION_KEY_PWD_CADUCADO_NEXT] = "/seguridad/"
        session.save()
        response = client.get(PWD_CADUCADO_URL)
        assert response.status_code == 200
        assert b"caduc" in response.content.lower()

    def test_post_exitoso_auto_login_y_redirect(self, client):
        from apps.seguridad.models import HistorialPassword

        u = _usuario_con_pwd()
        session = client.session
        session[SESSION_KEY_PWD_CADUCADO_USUARIO] = u.id
        session[SESSION_KEY_PWD_CADUCADO_NEXT] = "/seguridad/"
        session.save()
        nueva = "NuevaContraseña5#"
        response = client.post(
            PWD_CADUCADO_URL,
            {"password": nueva, "password_confirmacion": nueva},
        )
        assert response.status_code == 302
        assert response.url == "/seguridad/"
        # Historial debe quedar con motivo EXPIRACION
        hp = HistorialPassword.objects.filter(usuario=u).order_by("-fecha_cambio").first()
        assert hp is not None
        assert hp.motivo_cambio == HistorialPassword.Motivo.EXPIRACION
        # Y el usuario está autenticado tras el redirect
        # (force_login no se usó; el _procesar_form_password hace auth_login)
        assert "_auth_user_id" in client.session

    def test_post_pwd_invalida_no_redirige(self, client):
        u = _usuario_con_pwd()
        session = client.session
        session[SESSION_KEY_PWD_CADUCADO_USUARIO] = u.id
        session.save()
        response = client.post(
            PWD_CADUCADO_URL,
            {"password": "corta", "password_confirmacion": "corta"},
        )
        assert response.status_code == 200
        # sesión sigue activa
        assert client.session.get(SESSION_KEY_PWD_CADUCADO_USUARIO) == u.id
