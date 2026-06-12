"""Tests del CRUD Usuario (épica 1.8).

Cobertura:
  - Serializer: validate_username (lower + regex + unique + mensaje custom),
    validate_email (@oos.mx + unique), validate_clave_empleado (upper + unique),
    validate_first_name / last_name (strip + no vacío), tiene_2fa, sin password,
    tipo_usuario_clave/color expuestos read-only.
  - ViewSet: list paginado, filtros (estado, tipo_usuario, search), retrieve,
    create (estado=pending, link generado), patch parcial, delete.
  - Acciones custom: reenviar-link, inactivar (requiere motivo), reactivar,
    resetear-2fa (requiere motivo + elimina factor).
  - Sincronización Usuario.is_active con estado vía save().
  - Permisos: anónimo 403, superuser 200.
  - View HTML: anónimo 302/403, superuser 200.
"""

import pytest
from rest_framework import status

from apps.accounts.api.serializers import UsuarioSerializer
from apps.accounts.models import Usuario
from apps.accounts.tests.factories import TipoUsuarioFactory, UsuarioFactory
from apps.seguridad.models import Parametro, SegundoFactor
from apps.seguridad.tests.factories import SegundoFactorFactory

ENDPOINT = "/api/accounts/usuarios/"


# ---------------------------------------------------------------------------
# Serializer
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestUsuarioSerializer:
    def _payload(self, **overrides):
        # TipoUsuario único por ejecución para no chocar entre tests
        tipo = TipoUsuarioFactory(clave="SER_E18")
        data = {
            "username": "jperez",
            "first_name": "Juan",
            "last_name": "Pérez",
            "email": "jperez@oos.mx",
            "tipo_usuario": tipo.id,
        }
        data.update(overrides)
        return data

    def test_validate_username_lowercases_and_strips(self):
        s = UsuarioSerializer(data=self._payload(username="  JPerez  "))
        assert s.is_valid(), s.errors
        assert s.validated_data["username"] == "jperez"

    def test_validate_username_min_length(self):
        s = UsuarioSerializer(data=self._payload(username="ab"))
        assert not s.is_valid()
        assert "username" in s.errors

    def test_validate_username_rejects_invalid_chars(self):
        s = UsuarioSerializer(data=self._payload(username="user name"))
        assert not s.is_valid()
        assert "username" in s.errors

    def test_validate_username_duplicate_returns_custom_message(self):
        UsuarioFactory(username="taken")
        s = UsuarioSerializer(data=self._payload(username="taken"))
        assert not s.is_valid()
        assert "username" in s.errors
        msgs = " ".join(str(m) for m in s.errors["username"])
        assert "Ya existe un usuario con ese identificador." in msgs

    def test_validate_email_dominio_default_oos_mx(self):
        """Sin Parametro EMAIL_DOMAINS_ALLOWED, el helper hace fallback a oos.mx."""
        s = UsuarioSerializer(data=self._payload(email="jperez@gmail.com"))
        assert not s.is_valid()
        assert "email" in s.errors

    def test_validate_email_lowercases(self):
        s = UsuarioSerializer(data=self._payload(email="JPerez@OOS.MX"))
        assert s.is_valid(), s.errors
        assert s.validated_data["email"] == "jperez@oos.mx"

    def test_validate_email_duplicate_returns_custom_message(self):
        UsuarioFactory(email="ocupado@oos.mx")
        s = UsuarioSerializer(data=self._payload(email="ocupado@oos.mx"))
        assert not s.is_valid()
        assert "email" in s.errors

    def test_validate_email_acepta_dominios_del_parametro(self):
        """Si Parametro EMAIL_DOMAINS_ALLOWED lista varios dominios, los acepta todos."""
        Parametro.objects.create(
            clave="EMAIL_DOMAINS_ALLOWED",
            nombre="Dominios permitidos",
            valor="oos.mx,oos.mx",
            tipo_dato="string",
            categoria="mail",
        )
        for email in ("jperez@oos.mx", "consultor@oos.mx", "JOTRO@OOS.MX"):
            s = UsuarioSerializer(
                data=self._payload(username=f"u_{email.split('@')[0]}", email=email)
            )
            assert s.is_valid(), f"{email}: {s.errors}"

    def test_validate_email_rechaza_dominio_fuera_del_parametro(self):
        Parametro.objects.create(
            clave="EMAIL_DOMAINS_ALLOWED",
            nombre="Dominios permitidos",
            valor="oos.mx,oos.mx",
            tipo_dato="string",
            categoria="mail",
        )
        s = UsuarioSerializer(data=self._payload(email="otro@gmail.com"))
        assert not s.is_valid()
        assert "email" in s.errors
        msg = " ".join(str(m) for m in s.errors["email"])
        assert "@oos.mx" in msg and "@oos.mx" in msg

    def test_validate_clave_empleado_uppercase_or_blank(self):
        s = UsuarioSerializer(data=self._payload(clave_empleado="e001245"))
        assert s.is_valid(), s.errors
        assert s.validated_data["clave_empleado"] == "E001245"

    def test_validate_first_name_required(self):
        s = UsuarioSerializer(data=self._payload(first_name="   "))
        assert not s.is_valid()
        assert "first_name" in s.errors

    def test_validate_last_name_required(self):
        s = UsuarioSerializer(data=self._payload(last_name=""))
        assert not s.is_valid()
        assert "last_name" in s.errors

    def test_fields_no_incluyen_password(self):
        s = UsuarioSerializer(instance=UsuarioFactory(username="check_pwd"))
        assert "password" not in s.data
        assert "password" not in s.fields

    def test_tiene_2fa_false_sin_factor(self):
        u = UsuarioFactory(username="sin2fa")
        s = UsuarioSerializer(instance=u)
        assert s.data["tiene_2fa"] is False

    def test_tiene_2fa_true_con_factor_activo(self):
        u = UsuarioFactory(username="con2fa")
        SegundoFactorFactory(usuario=u, activo=True)
        s = UsuarioSerializer(instance=u)
        assert s.data["tiene_2fa"] is True

    def test_tipo_usuario_clave_y_color_expuestos(self):
        # Clave única para evitar reuse por django_get_or_create del factory
        tipo = TipoUsuarioFactory(clave="ADMIN_E18", nombre="Admin", color="danger")
        u = UsuarioFactory(username="tipo_test", tipo_usuario=tipo)
        s = UsuarioSerializer(instance=u)
        assert s.data["tipo_usuario_clave"] == "ADMIN_E18"
        assert s.data["tipo_usuario_color"] == "danger"


# ---------------------------------------------------------------------------
# Permisos
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestUsuarioPermissions:
    def test_anonymous_get_returns_403(self, api_client):
        response = api_client.get(ENDPOINT)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_anonymous_post_returns_403(self, api_client):
        response = api_client.post(ENDPOINT, {"username": "x"})
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_superuser_can_list(self, api_client_admin):
        response = api_client_admin.get(ENDPOINT)
        assert response.status_code == status.HTTP_200_OK


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestUsuarioCRUD:
    def test_list_returns_paginated(self, api_client_admin):
        UsuarioFactory.create_batch(3)
        response = api_client_admin.get(ENDPOINT)
        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert "results" in body and "count" in body
        assert body["count"] >= 3

    def test_list_search_por_email(self, api_client_admin):
        UsuarioFactory(username="ana", email="ana@oos.mx", first_name="Ana", last_name="López")
        UsuarioFactory(username="luis", email="luis@oos.mx", first_name="Luis", last_name="Pérez")
        response = api_client_admin.get(ENDPOINT + "?search=ana@oos")
        usernames = [u["username"] for u in response.json()["results"]]
        assert "ana" in usernames
        assert "luis" not in usernames

    def test_list_filter_estado(self, api_client_admin):
        UsuarioFactory(username="usr_active", estado="active")
        UsuarioFactory(username="usr_pending", estado="pending")
        response = api_client_admin.get(ENDPOINT + "?estado=pending")
        usernames = [u["username"] for u in response.json()["results"]]
        assert "usr_pending" in usernames
        assert "usr_active" not in usernames

    def test_excluir_inactivos_oculta_solo_inactive(self, api_client_admin):
        """?excluir_inactivos=true muestra active + pending pero oculta inactive."""
        UsuarioFactory(username="flt_active", estado="active")
        UsuarioFactory(username="flt_pending", estado="pending")
        UsuarioFactory(username="flt_inactive", estado="inactive")
        response = api_client_admin.get(ENDPOINT + "?excluir_inactivos=true")
        usernames = [u["username"] for u in response.json()["results"]]
        assert "flt_active" in usernames
        assert "flt_pending" in usernames  # los pending siguen visibles
        assert "flt_inactive" not in usernames

    def test_retrieve_existing(self, api_client_admin):
        u = UsuarioFactory(username="retrieve_me", email="retrieve_me@oos.mx")
        response = api_client_admin.get(f"{ENDPOINT}{u.id}/")
        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body["username"] == "retrieve_me"
        assert body["email"] == "retrieve_me@oos.mx"

    def test_create_genera_link_y_estado_pending(self, api_client_admin):
        tipo = TipoUsuarioFactory(clave="EMP_E18A")
        payload = {
            "username": "nuevo_usr",
            "first_name": "Nuevo",
            "last_name": "Usuario",
            "email": "nuevo_usr@oos.mx",
            "celular": "+52 81 0000 0000",
            "tipo_usuario": tipo.id,
        }
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.content
        body = response.json()
        assert body["estado"] == "pending"
        assert body["fecha_link_activacion"] is not None
        assert body["link_activacion_expira"] is not None
        u = Usuario.objects.get(username="nuevo_usr")
        assert u.is_active is False  # pending → is_active False

    def test_create_email_no_oos_falla(self, api_client_admin):
        payload = {
            "username": "bad_email",
            "first_name": "Bad",
            "last_name": "Mail",
            "email": "bad@gmail.com",
        }
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "email" in response.json()

    def test_patch_partial_update(self, api_client_admin):
        u = UsuarioFactory(username="to_update", first_name="Old", last_name="Name")
        response = api_client_admin.patch(
            f"{ENDPOINT}{u.id}/",
            {"first_name": "Updated"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        u.refresh_from_db()
        assert u.first_name == "Updated"
        assert u.last_name == "Name"  # no se tocó

    def test_destroy_removes(self, api_client_admin):
        u = UsuarioFactory(username="to_delete")
        response = api_client_admin.delete(f"{ENDPOINT}{u.id}/")
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not Usuario.objects.filter(id=u.id).exists()

    def test_destroy_tipo_usuario_en_uso_devuelve_409(self, api_client_admin):
        """DeleteProtegidoMixin: borrar un TipoUsuario referenciado devuelve 409 con mensaje legible."""
        tipo = TipoUsuarioFactory(clave="EN_USO")
        UsuarioFactory(username="usa_tipo", tipo_usuario=tipo)
        response = api_client_admin.delete(f"/api/accounts/tipos-usuario/{tipo.id}/")
        assert response.status_code == status.HTTP_409_CONFLICT
        body = response.json()
        assert "detail" in body
        assert "Inactívalo" in body["detail"]

    def test_create_sin_tipo_usuario_falla_desde_api(self, api_client_admin):
        """tipo_usuario es obligatorio en POST via API (regla del serializer)."""
        payload = {
            "username": "sin_tipo",
            "first_name": "Sin",
            "last_name": "Tipo",
            "email": "sin_tipo@oos.mx",
        }
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "tipo_usuario" in response.json()

    def test_patch_tipo_usuario_explicito_vacio_falla(self, api_client_admin):
        """PATCH que envía tipo_usuario=None falla (no se permite quitar el tipo)."""
        u = UsuarioFactory(
            username="quitar_tipo", tipo_usuario=TipoUsuarioFactory(clave="EMP_E18B")
        )
        response = api_client_admin.patch(
            f"{ENDPOINT}{u.id}/",
            {"tipo_usuario": None},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "tipo_usuario" in response.json()

    def test_patch_otros_campos_sin_enviar_tipo_es_ok(self, api_client_admin):
        """PATCH parcial sin tocar tipo_usuario es válido (caso: editar superuser sin tipo)."""
        u = UsuarioFactory(username="superlike", tipo_usuario=None)
        response = api_client_admin.patch(
            f"{ENDPOINT}{u.id}/",
            {"first_name": "Nuevo"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        u.refresh_from_db()
        assert u.first_name == "Nuevo"
        assert u.tipo_usuario is None  # sigue sin tipo, no se le exigió


# ---------------------------------------------------------------------------
# Acciones custom
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestUsuarioAccionesCustom:
    def test_reenviar_link_actualiza_fecha(self, api_client_admin):
        u = UsuarioFactory(username="reenviar", estado="pending")
        response = api_client_admin.post(
            f"{ENDPOINT}{u.id}/reenviar-link-activacion/",
            {},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body["fecha_link_activacion"] is not None
        assert body["link_activacion_expira"] is not None

    def test_inactivar_requiere_motivo(self, api_client_admin):
        u = UsuarioFactory(username="sin_motivo", estado="active")
        response = api_client_admin.post(
            f"{ENDPOINT}{u.id}/inactivar/",
            {"motivo": ""},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "motivo" in response.json()

    def test_inactivar_cambia_estado_y_is_active(self, api_client_admin):
        u = UsuarioFactory(username="usr_inactivar", estado="active")
        assert u.is_active is True
        response = api_client_admin.post(
            f"{ENDPOINT}{u.id}/inactivar/",
            {"motivo": "Cambio de rol"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        u.refresh_from_db()
        assert u.estado == "inactive"
        assert u.is_active is False

    def test_reactivar_pone_pending_y_genera_link(self, api_client_admin):
        u = UsuarioFactory(username="usr_reactivar", estado="inactive")
        response = api_client_admin.post(
            f"{ENDPOINT}{u.id}/reactivar/",
            {},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        u.refresh_from_db()
        assert u.estado == "pending"
        assert u.is_active is False  # pending sigue siendo not active
        assert u.fecha_link_activacion is not None
        assert u.link_activacion_expira is not None

    def test_resetear_2fa_requiere_motivo(self, api_client_admin):
        u = UsuarioFactory(username="r2fa_sin_motivo")
        SegundoFactorFactory(usuario=u, activo=True)
        response = api_client_admin.post(
            f"{ENDPOINT}{u.id}/resetear-2fa/",
            {},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "motivo" in response.json()

    def test_resetear_2fa_elimina_factor(self, api_client_admin):
        u = UsuarioFactory(username="r2fa_ok")
        SegundoFactorFactory(usuario=u, activo=True)
        assert SegundoFactor.objects.filter(usuario=u).exists()
        response = api_client_admin.post(
            f"{ENDPOINT}{u.id}/resetear-2fa/",
            {"motivo": "Usuario perdió el celular"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        assert not SegundoFactor.objects.filter(usuario=u).exists()

    def test_resetear_2fa_sin_factor_existente_no_falla(self, api_client_admin):
        """Si el usuario nunca configuró 2FA, el reset igual responde OK."""
        u = UsuarioFactory(username="r2fa_sin_factor")
        response = api_client_admin.post(
            f"{ENDPOINT}{u.id}/resetear-2fa/",
            {"motivo": "Limpieza preventiva"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body["elimino_factor_existente"] is False


# ---------------------------------------------------------------------------
# Sincronización de estado con is_active (cubre el .save() del modelo)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestUsuarioEstadoIsActiveSync:
    def test_estado_active_sincroniza_is_active_true(self):
        u = UsuarioFactory(username="sync_active", estado="active")
        u.refresh_from_db()
        assert u.is_active is True

    def test_estado_pending_sincroniza_is_active_false(self):
        u = UsuarioFactory(username="sync_pending", estado="pending")
        u.refresh_from_db()
        assert u.is_active is False


# ---------------------------------------------------------------------------
# View HTML (no DRF)
# ---------------------------------------------------------------------------


PANTALLA_URL = "/usuarios/usuarios/"


@pytest.mark.django_db
class TestUsuariosListView:
    def test_anonymous_redirects_or_forbidden(self, api_client):
        response = api_client.get(PANTALLA_URL)
        assert response.status_code in (status.HTTP_302_FOUND, status.HTTP_403_FORBIDDEN)

    def test_superuser_gets_200_with_template(self, api_client_admin):
        response = api_client_admin.get(PANTALLA_URL)
        assert response.status_code == status.HTTP_200_OK
        content = response.content.decode("utf-8")
        assert "Usuarios" in content
        assert 'id="usr-grid"' in content
        assert 'id="usr-panel"' in content
        # Las 2 tabs deben estar renderizadas
        assert 'data-tab="datos"' in content
        assert 'data-tab="acceso"' in content
