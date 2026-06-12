"""Tests del helper `enviar_link()` y `validar_token()` (épica 1.8-B)."""

from urllib.parse import urlparse

from django.core import mail

import pytest

from apps.accounts.services.email import (
    MOTIVO_ACTIVACION,
    MOTIVO_RESTABLECIMIENTO,
    enviar_link,
    validar_token,
)
from apps.accounts.tests.factories import TipoUsuarioFactory, UsuarioFactory


@pytest.mark.django_db
class TestEnviarLink:
    def test_envia_correo_de_activacion(self, settings):
        settings.SITE_URL = "https://oos.test"
        tipo = TipoUsuarioFactory(clave="MAIL_ACT")
        usuario = UsuarioFactory(email="dest@oos.mx", estado="pending", tipo_usuario=tipo)

        ok = enviar_link(usuario, MOTIVO_ACTIVACION)

        assert ok is True
        assert len(mail.outbox) == 1
        msg = mail.outbox[0]
        assert msg.to == ["dest@oos.mx"]
        assert "Activa tu cuenta" in msg.subject
        assert "/usuarios/activar/" in msg.body
        # multipart con HTML
        html_body = next(b for b, t in msg.alternatives if t == "text/html")
        assert "Activar mi cuenta" in html_body

    def test_envia_correo_de_restablecimiento(self, settings):
        settings.SITE_URL = "https://oos.test"
        tipo = TipoUsuarioFactory(clave="MAIL_RST")
        usuario = UsuarioFactory(email="rst@oos.mx", estado="active", tipo_usuario=tipo)

        ok = enviar_link(usuario, MOTIVO_RESTABLECIMIENTO)

        assert ok is True
        assert len(mail.outbox) == 1
        msg = mail.outbox[0]
        assert "Restablece tu contraseña" in msg.subject
        assert "/usuarios/restablecer/" in msg.body

    def test_motivo_invalido_devuelve_false(self):
        tipo = TipoUsuarioFactory(clave="MAIL_BAD")
        usuario = UsuarioFactory(estado="pending", tipo_usuario=tipo)
        assert enviar_link(usuario, "no-existe") is False
        assert len(mail.outbox) == 0

    def test_usuario_sin_email_devuelve_false(self):
        tipo = TipoUsuarioFactory(clave="MAIL_NOEM")
        usuario = UsuarioFactory(estado="pending", tipo_usuario=tipo)
        usuario.email = ""
        usuario.save(update_fields=["email"])
        assert enviar_link(usuario, MOTIVO_ACTIVACION) is False
        assert len(mail.outbox) == 0


@pytest.mark.django_db
class TestValidarToken:
    def test_token_valido_devuelve_usuario(self, settings):
        settings.SITE_URL = "https://oos.test"
        tipo = TipoUsuarioFactory(clave="TOK_OK")
        usuario = UsuarioFactory(email="tok@oos.mx", estado="pending", tipo_usuario=tipo)
        enviar_link(usuario, MOTIVO_ACTIVACION)
        url = next(token for token in mail.outbox[0].body.split() if "/activar/" in token)
        path = urlparse(url).path
        uidb64, token = path.rstrip("/").rsplit("/", 2)[-2:]

        recuperado = validar_token(uidb64, token)
        assert recuperado is not None
        assert recuperado.pk == usuario.pk

    def test_uid_corrupto_devuelve_none(self):
        assert validar_token("xx-corrupto", "abc") is None

    def test_token_corrupto_devuelve_none(self, settings):
        settings.SITE_URL = "https://oos.test"
        tipo = TipoUsuarioFactory(clave="TOK_BAD")
        usuario = UsuarioFactory(estado="pending", tipo_usuario=tipo)
        from django.utils.encoding import force_bytes
        from django.utils.http import urlsafe_base64_encode

        uidb64 = urlsafe_base64_encode(force_bytes(usuario.pk))
        assert validar_token(uidb64, "token-no-firmado") is None

    def test_token_invalidado_tras_cambiar_password(self, settings):
        """PasswordResetTokenGenerator firma con hash del password.
        Al cambiar password el token viejo deja de ser válido.
        """
        settings.SITE_URL = "https://oos.test"
        tipo = TipoUsuarioFactory(clave="TOK_REUSE")
        usuario = UsuarioFactory(email="reuse@oos.mx", estado="pending", tipo_usuario=tipo)
        enviar_link(usuario, MOTIVO_ACTIVACION)
        url = next(token for token in mail.outbox[0].body.split() if "/activar/" in token)
        path = urlparse(url).path
        uidb64, token = path.rstrip("/").rsplit("/", 2)[-2:]

        # cambio password
        usuario.set_password("Nueva1234!Strong")
        usuario.save(update_fields=["password"])

        assert validar_token(uidb64, token) is None
