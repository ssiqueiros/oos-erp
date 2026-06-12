"""Tests del CRUD TipoUsuario (épica 1.25).

Cobertura:
  - Serializer: validate_clave (upper + min 3), validate_nombre (strip + no vacío)
  - ViewSet: list, retrieve, create, partial_update, destroy
  - Permisos: anónimo → 403, superuser → OK vía PrivilegiosCacheMiddleware
  - Filtros: ?activo=, ?search=
"""

import pytest
from rest_framework import status

from apps.accounts.api.serializers import TipoUsuarioSerializer
from apps.accounts.models import TipoUsuario
from apps.accounts.tests.factories import TipoUsuarioFactory

ENDPOINT = "/api/accounts/tipos-usuario/"


# ---------------------------------------------------------------------------
# Serializer
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestTipoUsuarioSerializer:
    def test_validate_clave_uppercases(self):
        s = TipoUsuarioSerializer(data={"clave": "admin", "nombre": "Administrador"})
        assert s.is_valid(), s.errors
        assert s.validated_data["clave"] == "ADMIN"

    def test_validate_clave_strips(self):
        s = TipoUsuarioSerializer(data={"clave": "  admin  ", "nombre": "Administrador"})
        assert s.is_valid(), s.errors
        assert s.validated_data["clave"] == "ADMIN"

    def test_validate_clave_min_length(self):
        s = TipoUsuarioSerializer(data={"clave": "ab", "nombre": "Algo"})
        assert not s.is_valid()
        assert "clave" in s.errors

    def test_validate_nombre_strips(self):
        s = TipoUsuarioSerializer(data={"clave": "TSTNOM", "nombre": "  Admin  "})
        assert s.is_valid(), s.errors
        assert s.validated_data["nombre"] == "Admin"

    def test_validate_nombre_empty_fails(self):
        s = TipoUsuarioSerializer(data={"clave": "TSTNOMEMP", "nombre": "   "})
        assert not s.is_valid()
        assert "nombre" in s.errors


# ---------------------------------------------------------------------------
# Permisos
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestTipoUsuarioPermissions:
    def test_anonymous_get_returns_403(self, api_client):
        response = api_client.get(ENDPOINT)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_anonymous_post_returns_403(self, api_client):
        response = api_client.post(ENDPOINT, {"clave": "X", "nombre": "Y"})
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_superuser_can_list(self, api_client_admin):
        response = api_client_admin.get(ENDPOINT)
        assert response.status_code == status.HTTP_200_OK


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestTipoUsuarioCRUD:
    def test_list_returns_paginated(self, api_client_admin):
        TipoUsuarioFactory.create_batch(3)
        response = api_client_admin.get(ENDPOINT)
        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert "results" in body
        assert "count" in body
        assert body["count"] >= 3

    def test_list_filters_activo_true_by_default_when_param_sent(self, api_client_admin):
        TipoUsuarioFactory(clave="ACT", activo=True)
        TipoUsuarioFactory(clave="INA", activo=False)
        response = api_client_admin.get(ENDPOINT + "?activo=true")
        assert response.status_code == status.HTTP_200_OK
        claves = [item["clave"] for item in response.json()["results"]]
        assert "ACT" in claves
        assert "INA" not in claves

    def test_list_search_by_clave(self, api_client_admin):
        TipoUsuarioFactory(clave="VENDEDOR", nombre="Vendedor")
        TipoUsuarioFactory(clave="GERENTE", nombre="Gerente")
        response = api_client_admin.get(ENDPOINT + "?search=VEND")
        body = response.json()
        claves = [item["clave"] for item in body["results"]]
        assert "VENDEDOR" in claves
        assert "GERENTE" not in claves

    def test_retrieve_existing(self, api_client_admin):
        tipo = TipoUsuarioFactory(clave="GTE", nombre="Gerente", color="success")
        response = api_client_admin.get(f"{ENDPOINT}{tipo.id}/")
        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body["clave"] == "GTE"
        assert body["nombre"] == "Gerente"
        assert body["color"] == "success"

    def test_create_with_valid_data(self, api_client_admin):
        payload = {
            "clave": "supv",
            "nombre": "Supervisor",
            "color": "warning",
            "dias_caducidad_password": 60,
            "dias_aviso_caducidad": 7,
            "requiere_mfa": True,
            "activo": True,
        }
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.content
        body = response.json()
        assert body["clave"] == "SUPV"
        assert body["color"] == "warning"
        assert body["requiere_mfa"] is True
        assert TipoUsuario.objects.filter(clave="SUPV").exists()

    def test_create_with_duplicate_clave_fails(self, api_client_admin):
        TipoUsuarioFactory(clave="DUPL")
        payload = {"clave": "DUPL", "nombre": "Otro"}
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "clave" in response.json()

    def test_create_with_short_clave_fails(self, api_client_admin):
        payload = {"clave": "AB", "nombre": "Algo"}
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "clave" in response.json()

    def test_create_with_null_dias_caducidad(self, api_client_admin):
        """dias_caducidad_password puede ser null (nunca caduca)."""
        payload = {
            "clave": "INVI",
            "nombre": "Invitado",
            "color": "neutral",
            "dias_caducidad_password": None,
            "dias_aviso_caducidad": None,
            "requiere_mfa": False,
            "activo": True,
        }
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED
        body = response.json()
        assert body["dias_caducidad_password"] is None
        assert body["dias_aviso_caducidad"] is None

    def test_patch_updates_partial(self, api_client_admin):
        tipo = TipoUsuarioFactory(clave="EMP", nombre="Empleado", color="neutral")
        response = api_client_admin.patch(
            f"{ENDPOINT}{tipo.id}/",
            {"color": "success", "requiere_mfa": True},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        tipo.refresh_from_db()
        assert tipo.color == "success"
        assert tipo.requiere_mfa is True
        assert tipo.nombre == "Empleado"  # no se tocó

    def test_destroy_removes(self, api_client_admin):
        tipo = TipoUsuarioFactory(clave="BORR")
        response = api_client_admin.delete(f"{ENDPOINT}{tipo.id}/")
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not TipoUsuario.objects.filter(id=tipo.id).exists()


# ---------------------------------------------------------------------------
# View de pantalla (HTML, no DRF)
# ---------------------------------------------------------------------------


PANTALLA_URL = "/usuarios/tipos-usuario/"


@pytest.mark.django_db
class TestTiposUsuarioListView:
    def test_anonymous_redirects_or_forbidden(self, api_client):
        """Sin sesión, el decorador @require_privilegio debe rechazar acceso."""
        response = api_client.get(PANTALLA_URL)
        # Puede ser 302 (redirect a login) o 403 dependiendo del decorador.
        assert response.status_code in (
            status.HTTP_302_FOUND,
            status.HTTP_403_FORBIDDEN,
        )

    def test_superuser_gets_200_with_template(self, api_client_admin):
        """Superuser pasa el bypass de privilegios y renderiza el template."""
        response = api_client_admin.get(PANTALLA_URL)
        assert response.status_code == status.HTTP_200_OK
        content = response.content.decode("utf-8")
        # Verifica que el template renderice elementos clave.
        assert "Tipos de usuario" in content
        assert 'id="tu-grid"' in content
