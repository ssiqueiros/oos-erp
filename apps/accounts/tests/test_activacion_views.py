"""Tests del flujo end-to-end de activación y restablecimiento (épica 1.8-B).

Cubre las vistas públicas `accounts:activar`, `accounts:restablecer` y los
endpoints API `cancelar_invitacion` / `restablecer_pwd` del UsuarioViewSet,
así como la integración con `enviar_link()` (correo real al outbox de tests).
"""

from urllib.parse import urlparse

from django.core import mail
from django.urls import reverse

import pytest
from rest_framework import status

from apps.accounts.models import Usuario
from apps.accounts.services.email import MOTIVO_ACTIVACION
from apps.accounts.tests.factories import TipoUsuarioFactory, UsuarioFactory
from apps.seguridad.models import BitacoraAccion

PASSWORD_FUERTE = "Nueva1234!Strong"


def _extraer_uidb64_token_de_email(motivo_url_part: str) -> tuple[str, str]:
    """Lee el outbox de tests y extrae uidb64 + token de la URL del correo."""
    assert mail.outbox, "No se mandó ningún correo"
    cuerpo = mail.outbox[-1].body
    url = next(token for token in cuerpo.split() if motivo_url_part in token)
    path = urlparse(url).path
    uidb64, token = path.rstrip("/").rsplit("/", 2)[-2:]
    return uidb64, token


@pytest.mark.django_db
class TestVistaActivar:
    def _crear_pendiente(self, **overrides):
        tipo = overrides.pop("tipo", None) or TipoUsuarioFactory(clave="ACTIV_E18B")
        usuario = UsuarioFactory(
            username="invitada",
            email="invitada@oos.mx",
            estado="pending",
            tipo_usuario=tipo,
            **overrides,
        )
        usuario.set_unusable_password()
        usuario.save(update_fields=["password"])
        return usuario

    def test_get_con_token_valido_renderiza_form(self, client, settings):
        settings.SITE_URL = "http://testserver"
        usuario = self._crear_pendiente()
        from apps.accounts.services.email import enviar_link

        enviar_link(usuario, MOTIVO_ACTIVACION)
        uidb64, token = _extraer_uidb64_token_de_email("/activar/")

        response = client.get(
            reverse("accounts:activar", kwargs={"uidb64": uidb64, "token": token})
        )
        assert response.status_code == 200
        assert b"Activa tu cuenta" in response.content
        assert b'name="password"' in response.content

    def test_post_con_password_valido_activa_y_loguea(self, client, settings):
        settings.SITE_URL = "http://testserver"
        usuario = self._crear_pendiente()
        from apps.accounts.services.email import enviar_link

        enviar_link(usuario, MOTIVO_ACTIVACION)
        uidb64, token = _extraer_uidb64_token_de_email("/activar/")

        response = client.post(
            reverse("accounts:activar", kwargs={"uidb64": uidb64, "token": token}),
            {"password": PASSWORD_FUERTE, "password_confirmacion": PASSWORD_FUERTE},
        )
        assert response.status_code == 302
        usuario.refresh_from_db()
        assert usuario.estado == "active"
        assert usuario.is_active is True
        assert usuario.check_password(PASSWORD_FUERTE)
        assert usuario.fecha_ultimo_cambio_password is not None

    def test_post_con_passwords_distintos_falla(self, client, settings):
        settings.SITE_URL = "http://testserver"
        usuario = self._crear_pendiente()
        from apps.accounts.services.email import enviar_link

        enviar_link(usuario, MOTIVO_ACTIVACION)
        uidb64, token = _extraer_uidb64_token_de_email("/activar/")

        response = client.post(
            reverse("accounts:activar", kwargs={"uidb64": uidb64, "token": token}),
            {"password": PASSWORD_FUERTE, "password_confirmacion": "Otra1234!Strong"},
        )
        assert response.status_code == 200
        assert b"no coinciden" in response.content
        usuario.refresh_from_db()
        assert usuario.estado == "pending"

    def test_post_con_password_debil_falla(self, client, settings):
        settings.SITE_URL = "http://testserver"
        usuario = self._crear_pendiente()
        from apps.accounts.services.email import enviar_link

        enviar_link(usuario, MOTIVO_ACTIVACION)
        uidb64, token = _extraer_uidb64_token_de_email("/activar/")

        response = client.post(
            reverse("accounts:activar", kwargs={"uidb64": uidb64, "token": token}),
            {"password": "abcdefghij", "password_confirmacion": "abcdefghij"},
        )
        assert response.status_code == 200
        usuario.refresh_from_db()
        assert usuario.estado == "pending"
        # Algún error visible
        assert b"contrase\xc3\xb1a" in response.content.lower()

    def test_token_invalido_devuelve_link_invalido(self, client):
        usuario = self._crear_pendiente()
        from django.utils.encoding import force_bytes
        from django.utils.http import urlsafe_base64_encode

        uidb64 = urlsafe_base64_encode(force_bytes(usuario.pk))
        response = client.get(
            reverse("accounts:activar", kwargs={"uidb64": uidb64, "token": "fake-token"})
        )
        assert response.status_code == 400
        assert b"ya no es v\xc3\xa1lido" in response.content

    def test_usuario_no_pending_no_puede_activar(self, client, settings):
        settings.SITE_URL = "http://testserver"
        usuario = self._crear_pendiente()
        from apps.accounts.services.email import enviar_link

        enviar_link(usuario, MOTIVO_ACTIVACION)
        uidb64, token = _extraer_uidb64_token_de_email("/activar/")
        usuario.estado = "active"
        usuario.save(update_fields=["estado", "is_active"])

        response = client.get(
            reverse("accounts:activar", kwargs={"uidb64": uidb64, "token": token})
        )
        assert response.status_code == 400


@pytest.mark.django_db
class TestVistaRestablecer:
    def _crear_activo(self):
        tipo = TipoUsuarioFactory(clave="RST_E18B")
        usuario = UsuarioFactory(
            username="activa", email="activa@oos.mx", estado="active", tipo_usuario=tipo
        )
        usuario.set_password("Vieja1234!Strong")
        usuario.save(update_fields=["password"])
        return usuario

    def test_flujo_completo_restablecimiento(self, client, settings):
        settings.SITE_URL = "http://testserver"
        usuario = self._crear_activo()
        from apps.accounts.services.email import MOTIVO_RESTABLECIMIENTO, enviar_link

        enviar_link(usuario, MOTIVO_RESTABLECIMIENTO)
        uidb64, token = _extraer_uidb64_token_de_email("/restablecer/")

        response = client.post(
            reverse("accounts:restablecer", kwargs={"uidb64": uidb64, "token": token}),
            {"password": "Renacida1!Strong", "password_confirmacion": "Renacida1!Strong"},
        )
        assert response.status_code == 302
        usuario.refresh_from_db()
        assert usuario.check_password("Renacida1!Strong")
        assert usuario.estado == "active"  # no cambia el estado


@pytest.mark.django_db
class TestPerformCreateMandaCorreo:
    def test_crear_usuario_via_api_envia_correo_de_activacion(
        self, api_client_admin, programas_auditados, privilegios_base, settings
    ):
        settings.SITE_URL = "http://testserver"
        tipo = TipoUsuarioFactory(clave="CRE_E18B")
        BitacoraAccion.objects.all().delete()
        mail.outbox = []

        response = api_client_admin.post(
            "/api/accounts/usuarios/",
            {
                "username": "nueva18b",
                "first_name": "Nueva",
                "last_name": "T18B",
                "email": "nueva18b@oos.mx",
                "tipo_usuario": tipo.id,
            },
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        assert len(mail.outbox) == 1
        assert "Activa tu cuenta" in mail.outbox[0].subject
        # Password unusable (admin no la fija)
        usuario = Usuario.objects.get(username="nueva18b")
        assert not usuario.has_usable_password()


@pytest.mark.django_db
class TestCancelarInvitacion:
    def test_cancela_invitacion_a_cuenta_pendiente(
        self, api_client_admin, programas_auditados, privilegios_base
    ):
        tipo = TipoUsuarioFactory(clave="CAN_E18B")
        usuario = UsuarioFactory(
            username="cancelable",
            email="cancelable@oos.mx",
            estado="pending",
            tipo_usuario=tipo,
        )
        BitacoraAccion.objects.all().delete()

        response = api_client_admin.post(
            f"/api/accounts/usuarios/{usuario.id}/cancelar-invitacion/",
            {"motivo": "Renuncia antes de activar"},
            format="json",
        )
        assert response.status_code == 200
        usuario.refresh_from_db()
        assert usuario.estado == "inactive"
        assert usuario.fecha_link_activacion is None
        assert usuario.link_activacion_expira is None

        entrada = BitacoraAccion.objects.filter(
            accion="CANCELAR_INVITACION", registro_id=usuario.id
        ).first()
        assert entrada is not None
        assert "Renuncia antes de activar" in entrada.descripcion

    def test_no_se_puede_cancelar_invitacion_a_cuenta_activa(
        self, api_client_admin, programas_auditados, privilegios_base
    ):
        tipo = TipoUsuarioFactory(clave="CAN_AC_E18B")
        usuario = UsuarioFactory(username="activa_cancel", estado="active", tipo_usuario=tipo)

        response = api_client_admin.post(
            f"/api/accounts/usuarios/{usuario.id}/cancelar-invitacion/",
            {"motivo": "Equivocación"},
            format="json",
        )
        assert response.status_code == 400

    def test_requiere_motivo(self, api_client_admin, programas_auditados, privilegios_base):
        tipo = TipoUsuarioFactory(clave="CAN_NM_E18B")
        usuario = UsuarioFactory(username="sinmotivo", estado="pending", tipo_usuario=tipo)

        response = api_client_admin.post(
            f"/api/accounts/usuarios/{usuario.id}/cancelar-invitacion/", {}, format="json"
        )
        assert response.status_code == 400
        assert "motivo" in response.data


@pytest.mark.django_db
class TestRestablecerPwdAdmin:
    def test_admin_dispara_correo_de_reset_a_cuenta_activa(
        self, api_client_admin, programas_auditados, privilegios_base, settings
    ):
        settings.SITE_URL = "http://testserver"
        tipo = TipoUsuarioFactory(clave="RPA_E18B")
        usuario = UsuarioFactory(
            username="con_pwd", email="con_pwd@oos.mx", estado="active", tipo_usuario=tipo
        )
        BitacoraAccion.objects.all().delete()
        mail.outbox = []

        response = api_client_admin.post(f"/api/accounts/usuarios/{usuario.id}/restablecer-pwd/")
        assert response.status_code == 200
        assert len(mail.outbox) == 1
        assert "Restablece tu contraseña" in mail.outbox[0].subject

        entrada = BitacoraAccion.objects.filter(
            accion="RESTABLECER_PWD", registro_id=usuario.id
        ).first()
        assert entrada is not None

    def test_no_aplica_a_cuenta_pendiente(
        self, api_client_admin, programas_auditados, privilegios_base
    ):
        tipo = TipoUsuarioFactory(clave="RPA_PEN_E18B")
        usuario = UsuarioFactory(username="pen_pwd", estado="pending", tipo_usuario=tipo)

        response = api_client_admin.post(f"/api/accounts/usuarios/{usuario.id}/restablecer-pwd/")
        assert response.status_code == 400


@pytest.mark.django_db
class TestReenviarYReactivarMandanCorreo:
    def test_reenviar_link_manda_correo(
        self, api_client_admin, programas_auditados, privilegios_base, settings
    ):
        settings.SITE_URL = "http://testserver"
        tipo = TipoUsuarioFactory(clave="RNV_E18B")
        usuario = UsuarioFactory(
            username="reenv", email="reenv@oos.mx", estado="pending", tipo_usuario=tipo
        )
        mail.outbox = []

        response = api_client_admin.post(
            f"/api/accounts/usuarios/{usuario.id}/reenviar-link-activacion/"
        )
        assert response.status_code == 200
        assert len(mail.outbox) == 1

    def test_reactivar_manda_correo(
        self, api_client_admin, programas_auditados, privilegios_base, settings
    ):
        settings.SITE_URL = "http://testserver"
        tipo = TipoUsuarioFactory(clave="RAC_E18B")
        usuario = UsuarioFactory(
            username="reac", email="reac@oos.mx", estado="inactive", tipo_usuario=tipo
        )
        mail.outbox = []

        response = api_client_admin.post(f"/api/accounts/usuarios/{usuario.id}/reactivar/")
        assert response.status_code == 200
        assert len(mail.outbox) == 1
        usuario.refresh_from_db()
        assert usuario.estado == "pending"
