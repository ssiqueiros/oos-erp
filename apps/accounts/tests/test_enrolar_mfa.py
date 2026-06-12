"""Tests del enrolamiento 2FA — épica 1.6-C.

Cubre:
  - Helpers nuevos del service: generar_otpauth_uri, generar_qr_svg,
    crear_o_actualizar_sf_pendiente, activar_sf_y_generar_backup.
  - Login con MFA exigido pero sin SF activo redirige a /enrolar-mfa/.
  - View enrolar_mfa: pasos choose → enroll-app → done con códigos backup
    y entrada al sistema.
  - View enrolar_mfa: pasos choose → enroll-email → done.
  - "Cambiar método" regresa al choose.
  - Códigos incorrectos no activan el SF.
  - Acceso sin sesión pendiente redirige a login.
"""

from __future__ import annotations

from django.core.cache import cache
from django.utils import timezone

import pyotp
import pytest

from apps.accounts.services.mfa import (
    activar_sf_y_generar_backup,
    cifrar_secret,
    crear_o_actualizar_sf_pendiente,
    descifrar_secret,
    generar_otpauth_uri,
    generar_qr_svg,
    generar_secret_totp,
)
from apps.accounts.tests.factories import TipoUsuarioFactory, UsuarioFactory
from apps.accounts.views import (
    SESSION_KEY_ENROLAR_BACKUP,
    SESSION_KEY_ENROLAR_METODO,
    SESSION_KEY_ENROLAR_NEXT,
    SESSION_KEY_ENROLAR_RECORDARME,
    SESSION_KEY_ENROLAR_USUARIO,
)
from apps.seguridad.models import Parametro, SegundoFactor

LOGIN_URL = "/usuarios/login/"
ENROLAR_URL = "/usuarios/enrolar-mfa/"
PWD_VALIDA = "ContraseñaSegura1!"


def _usuario_con_pwd(**extra):
    u = UsuarioFactory(estado="active", **extra)
    u.set_password(PWD_VALIDA)
    u.fecha_ultimo_cambio_password = timezone.now()
    u.save()
    return u


def _set_parametro(clave, valor, tipo="bool", categoria="mfa"):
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


def _sesion_enrolar(client, usuario, next_url="/", recordarme=False):
    session = client.session
    session[SESSION_KEY_ENROLAR_USUARIO] = usuario.id
    session[SESSION_KEY_ENROLAR_NEXT] = next_url
    session[SESSION_KEY_ENROLAR_RECORDARME] = recordarme
    session.save()


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


# ---------------------------------------------------------------------------
# Service helpers
# ---------------------------------------------------------------------------


class TestOtpauthUri:
    def test_uri_incluye_secret_e_issuer(self):
        u = type("Stub", (), {"email": "user@oos.mx", "username": "user"})()
        uri = generar_otpauth_uri(u, "JBSWY3DPEHPK3PXP")
        assert uri.startswith("otpauth://totp/")
        assert "JBSWY3DPEHPK3PXP" in uri
        assert "OOS%20Sistemas" in uri
        assert "user%40oos.mx" in uri  # email url-encoded

    def test_uri_usa_username_si_no_hay_email(self):
        u = type("Stub", (), {"email": "", "username": "anon"})()
        uri = generar_otpauth_uri(u, "AAAA")
        assert "anon%40oos.mx" in uri


class TestQrSvg:
    def test_genera_svg_valido(self):
        uri = "otpauth://totp/test:user?secret=ABCDEFGH&issuer=test"
        svg = generar_qr_svg(uri)
        assert svg.startswith("<?xml") or svg.startswith("<svg")
        assert "</svg>" in svg


@pytest.mark.django_db
class TestCrearOActualizarSfPendiente:
    def test_crea_sf_totp_con_secret_cifrado(self):
        u = UsuarioFactory()
        sf = crear_o_actualizar_sf_pendiente(u, SegundoFactor.Tipo.TOTP)
        assert sf.activo is False
        assert sf.tipo == SegundoFactor.Tipo.TOTP
        assert sf.secret_cifrado
        # Debe poder descifrarse a base32 válido
        plain = descifrar_secret(sf.secret_cifrado)
        assert len(plain) == 32

    def test_crea_sf_email_sin_secret(self):
        u = UsuarioFactory()
        sf = crear_o_actualizar_sf_pendiente(u, SegundoFactor.Tipo.EMAIL)
        assert sf.tipo == SegundoFactor.Tipo.EMAIL
        assert sf.activo is False
        assert sf.secret_cifrado == ""

    def test_sobrescribe_sf_existente(self):
        u = UsuarioFactory()
        sf1 = crear_o_actualizar_sf_pendiente(u, SegundoFactor.Tipo.TOTP)
        cifrado_previo = sf1.secret_cifrado
        sf2 = crear_o_actualizar_sf_pendiente(u, SegundoFactor.Tipo.TOTP)
        assert sf1.pk == sf2.pk
        assert sf2.secret_cifrado != cifrado_previo  # secret regenerado


@pytest.mark.django_db
class TestActivarSfYGenerarBackup:
    def test_marca_activo_y_genera_codigos(self):
        u = UsuarioFactory()
        sf = crear_o_actualizar_sf_pendiente(u, SegundoFactor.Tipo.TOTP)
        codigos = activar_sf_y_generar_backup(sf)
        sf.refresh_from_db()
        assert sf.activo is True
        assert sf.fecha_activacion is not None
        assert len(codigos) >= 5
        assert len(sf.codigos_backup) == len(codigos)
        # Los códigos plain NO se guardaron tal cual
        for plain in codigos:
            assert plain not in sf.codigos_backup


# ---------------------------------------------------------------------------
# Integración login → enrolar
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestLoginRedirigeAEnrolar:
    def test_tipo_requiere_mfa_sin_sf_redirige_a_enrolar(self, client):
        tipo = TipoUsuarioFactory(clave="ADMIN_NEEDS_MFA", requiere_mfa=True)
        u = _usuario_con_pwd(tipo_usuario=tipo)
        response = client.post(
            LOGIN_URL, {"username": u.username, "password": PWD_VALIDA, "next": "/seguridad/"}
        )
        assert response.status_code == 302
        assert response.url == ENROLAR_URL
        assert client.session.get(SESSION_KEY_ENROLAR_USUARIO) == u.id
        assert client.session.get(SESSION_KEY_ENROLAR_NEXT) == "/seguridad/"

    def test_sf_inactivo_tambien_redirige_a_enrolar(self, client):
        tipo = TipoUsuarioFactory(clave="ADMIN_PENDING", requiere_mfa=True)
        u = _usuario_con_pwd(tipo_usuario=tipo)
        SegundoFactor.objects.create(
            usuario=u,
            tipo=SegundoFactor.Tipo.TOTP,
            secret_cifrado=cifrar_secret(generar_secret_totp()),
            activo=False,
        )
        response = client.post(LOGIN_URL, {"username": u.username, "password": PWD_VALIDA})
        assert response.status_code == 302
        assert response.url == ENROLAR_URL


# ---------------------------------------------------------------------------
# View /usuarios/enrolar-mfa/ — acceso
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestEnrolarAcceso:
    def test_sin_sesion_redirige_a_login(self, client):
        response = client.get(ENROLAR_URL)
        assert response.status_code == 302
        assert response.url == LOGIN_URL

    def test_usuario_inexistente_en_sesion_limpia(self, client):
        session = client.session
        session[SESSION_KEY_ENROLAR_USUARIO] = 99999
        session.save()
        response = client.get(ENROLAR_URL)
        assert response.status_code == 302
        assert SESSION_KEY_ENROLAR_USUARIO not in client.session


# ---------------------------------------------------------------------------
# View — paso choose
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestPasoChoose:
    def test_get_renderiza_dos_opciones(self, client):
        u = _usuario_con_pwd(email="ok@oos.mx")
        _sesion_enrolar(client, u)
        response = client.get(ENROLAR_URL)
        assert response.status_code == 200
        assert b"Aplicaci" in response.content
        assert b"Correo" in response.content

    def test_sin_email_no_muestra_opcion_correo(self, client):
        u = _usuario_con_pwd(email="")
        _sesion_enrolar(client, u)
        response = client.get(ENROLAR_URL)
        assert response.status_code == 200
        assert b"Aplicaci" in response.content
        # No debe ofrecer correo si no hay email
        assert b'value="email"' not in response.content

    def test_elegir_app_crea_sf_y_pasa_a_enroll_app(self, client):
        u = _usuario_con_pwd()
        _sesion_enrolar(client, u)
        response = client.post(ENROLAR_URL, {"accion": "elegir_metodo", "metodo": "app"})
        assert response.status_code == 200
        assert client.session.get(SESSION_KEY_ENROLAR_METODO) == "app"
        sf = SegundoFactor.objects.get(usuario=u)
        assert sf.activo is False
        # En el paso enroll-app aparece el secret manual.
        assert b"Captura este c" in response.content

    def test_elegir_email_envia_codigo(self, client, mailoutbox):
        u = _usuario_con_pwd(email="enr@oos.mx")
        _sesion_enrolar(client, u)
        response = client.post(ENROLAR_URL, {"accion": "elegir_metodo", "metodo": "email"})
        assert response.status_code == 200
        assert client.session.get(SESSION_KEY_ENROLAR_METODO) == "email"
        assert len(mailoutbox) == 1


# ---------------------------------------------------------------------------
# View — paso enroll-app
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestPasoEnrollApp:
    def _setup(self, client):
        u = _usuario_con_pwd()
        _sesion_enrolar(client, u, next_url="/dashboard/")
        client.post(ENROLAR_URL, {"accion": "elegir_metodo", "metodo": "app"})
        sf = SegundoFactor.objects.get(usuario=u)
        secret = descifrar_secret(sf.secret_cifrado)
        return u, sf, secret

    def test_codigo_correcto_activa_y_muestra_backup(self, client):
        u, sf, secret = self._setup(client)
        codigo = pyotp.TOTP(secret).now()
        response = client.post(ENROLAR_URL, {"accion": "verificar", "codigo": codigo})
        assert response.status_code == 200
        sf.refresh_from_db()
        assert sf.activo is True
        assert sf.codigos_backup is not None
        backup = client.session.get(SESSION_KEY_ENROLAR_BACKUP)
        assert backup is not None
        assert len(backup) >= 5
        # Render del paso done con códigos
        assert b"2FA activado" in response.content

    def test_codigo_incorrecto_no_activa(self, client):
        u, sf, _ = self._setup(client)
        response = client.post(ENROLAR_URL, {"accion": "verificar", "codigo": "000000"})
        assert response.status_code == 200
        sf.refresh_from_db()
        assert sf.activo is False
        assert b"incorrecto" in response.content.lower()

    def test_cambiar_metodo_regresa_a_choose(self, client):
        u, _sf, _ = self._setup(client)
        response = client.post(ENROLAR_URL, {"accion": "cambiar_metodo"})
        assert response.status_code == 200
        assert SESSION_KEY_ENROLAR_METODO not in client.session


# ---------------------------------------------------------------------------
# View — paso enroll-email
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestPasoEnrollEmail:
    def _setup(self, client, mailoutbox):
        u = _usuario_con_pwd(email="enr2@oos.mx")
        _sesion_enrolar(client, u)
        client.post(ENROLAR_URL, {"accion": "elegir_metodo", "metodo": "email"})
        cuerpo = mailoutbox[0].body
        codigo = next(line.strip() for line in cuerpo.splitlines() if line.strip().isdigit())
        return u, codigo

    def test_codigo_email_correcto_activa(self, client, mailoutbox):
        u, codigo = self._setup(client, mailoutbox)
        response = client.post(ENROLAR_URL, {"accion": "verificar", "codigo": codigo})
        assert response.status_code == 200
        sf = SegundoFactor.objects.get(usuario=u)
        assert sf.activo is True
        backup = client.session.get(SESSION_KEY_ENROLAR_BACKUP)
        assert backup is not None

    def test_codigo_email_incorrecto_no_activa(self, client, mailoutbox):
        u, _codigo = self._setup(client, mailoutbox)
        response = client.post(ENROLAR_URL, {"accion": "verificar", "codigo": "999999"})
        assert response.status_code == 200
        sf = SegundoFactor.objects.get(usuario=u)
        assert sf.activo is False


# ---------------------------------------------------------------------------
# View — paso done → terminar
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestPasoDoneYTerminar:
    def test_terminar_loguea_y_redirige(self, client):
        u = _usuario_con_pwd()
        _sesion_enrolar(client, u, next_url="/seguridad/")
        client.post(ENROLAR_URL, {"accion": "elegir_metodo", "metodo": "app"})
        sf = SegundoFactor.objects.get(usuario=u)
        codigo = pyotp.TOTP(descifrar_secret(sf.secret_cifrado)).now()
        client.post(ENROLAR_URL, {"accion": "verificar", "codigo": codigo})

        response = client.post(ENROLAR_URL, {"accion": "terminar"})
        assert response.status_code == 302
        assert response.url == "/seguridad/"
        assert "_auth_user_id" in client.session
        # Sesión de enrolamiento limpia
        assert SESSION_KEY_ENROLAR_USUARIO not in client.session
        assert SESSION_KEY_ENROLAR_BACKUP not in client.session

    def test_terminar_sin_backup_no_loguea(self, client):
        u = _usuario_con_pwd()
        _sesion_enrolar(client, u)
        response = client.post(ENROLAR_URL, {"accion": "terminar"})
        assert response.status_code == 200
        assert "_auth_user_id" not in client.session
