"""Tests del CRUD Privilegio (épica 1.28).

Cobertura:
  - Serializer: validate_clave (upper + min 3), validate_nombre (strip + no vacío)
  - ViewSet: list, retrieve, create, partial_update, destroy
  - Permisos: anónimo → 403, superuser → OK vía PrivilegiosCacheMiddleware
  - Filtros: ?activo=, ?base=, ?search=
"""

import pytest
from rest_framework import status

from apps.seguridad.api.serializers import PrivilegioSerializer
from apps.seguridad.models import Privilegio
from apps.seguridad.tests.factories import PrivilegioFactory

ENDPOINT = "/api/seguridad/privilegios/"


# ---------------------------------------------------------------------------
# Serializer
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestPrivilegioSerializer:
    def test_validate_clave_uppercases(self):
        s = PrivilegioSerializer(data={"clave": "test", "nombre": "Prueba"})
        assert s.is_valid(), s.errors
        assert s.validated_data["clave"] == "TEST"

    def test_validate_clave_strips(self):
        s = PrivilegioSerializer(data={"clave": "  test  ", "nombre": "Prueba"})
        assert s.is_valid(), s.errors
        assert s.validated_data["clave"] == "TEST"

    def test_validate_clave_min_length(self):
        s = PrivilegioSerializer(data={"clave": "ab", "nombre": "Algo"})
        assert not s.is_valid()
        assert "clave" in s.errors

    def test_validate_nombre_strips(self):
        s = PrivilegioSerializer(data={"clave": "TSTNOM", "nombre": "  Consultar  "})
        assert s.is_valid(), s.errors
        assert s.validated_data["nombre"] == "Consultar"

    def test_validate_nombre_empty_fails(self):
        s = PrivilegioSerializer(data={"clave": "TSTNOMEMP", "nombre": "   "})
        assert not s.is_valid()
        assert "nombre" in s.errors


# ---------------------------------------------------------------------------
# Permisos
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestPrivilegioPermissions:
    def test_anonymous_get_returns_403(self, api_client):
        response = api_client.get(ENDPOINT)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_anonymous_post_returns_403(self, api_client):
        response = api_client.post(ENDPOINT, {"clave": "XYZ", "nombre": "Y"})
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_superuser_can_list(self, api_client_admin):
        response = api_client_admin.get(ENDPOINT)
        assert response.status_code == status.HTTP_200_OK


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestPrivilegioCRUD:
    def test_list_returns_paginated(self, api_client_admin):
        PrivilegioFactory.create_batch(3)
        response = api_client_admin.get(ENDPOINT)
        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert "results" in body
        assert "count" in body
        # privilegios_base aporta 5, más los 3 creados aquí.
        assert body["count"] >= 8

    def test_list_filters_activo_true(self, api_client_admin):
        PrivilegioFactory(clave="ACT001", activo=True)
        PrivilegioFactory(clave="INA001", activo=False)
        response = api_client_admin.get(ENDPOINT + "?activo=true")
        assert response.status_code == status.HTTP_200_OK
        claves = [item["clave"] for item in response.json()["results"]]
        assert "ACT001" in claves
        assert "INA001" not in claves

    def test_list_filters_base_true(self, api_client_admin):
        """?base=true filtra solo los base (CONS/ALTA/MOD/DEL del fixture)."""
        PrivilegioFactory(clave="NOBASE", base=False)
        response = api_client_admin.get(ENDPOINT + "?base=true")
        assert response.status_code == status.HTTP_200_OK
        claves = [item["clave"] for item in response.json()["results"]]
        assert "CONS" in claves
        assert "NOBASE" not in claves

    def test_list_search_by_clave(self, api_client_admin):
        PrivilegioFactory(clave="AUTORIZAR", nombre="Autorizar")
        PrivilegioFactory(clave="IMPRIMIR", nombre="Imprimir")
        response = api_client_admin.get(ENDPOINT + "?search=AUTO")
        body = response.json()
        claves = [item["clave"] for item in body["results"]]
        assert "AUTORIZAR" in claves
        assert "IMPRIMIR" not in claves

    def test_retrieve_existing(self, api_client_admin):
        priv = PrivilegioFactory(clave="VERX", nombre="Visualizar", base=True, orden=10)
        response = api_client_admin.get(f"{ENDPOINT}{priv.id}/")
        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body["clave"] == "VERX"
        assert body["nombre"] == "Visualizar"
        assert body["base"] is True
        assert body["orden"] == 10

    def test_create_with_valid_data(self, api_client_admin):
        payload = {
            "clave": "imp",
            "nombre": "Imprimir",
            "base": False,
            "orden": 6,
            "activo": True,
        }
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.content
        body = response.json()
        assert body["clave"] == "IMP"
        assert body["nombre"] == "Imprimir"
        assert body["base"] is False
        assert body["orden"] == 6
        assert Privilegio.objects.filter(clave="IMP").exists()

    def test_create_with_duplicate_clave_fails(self, api_client_admin):
        PrivilegioFactory(clave="DUPL")
        payload = {"clave": "DUPL", "nombre": "Otro"}
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        body = response.json()
        assert "clave" in body
        # Mensaje en es-MX correcto (masculino, sin barras un/a, este/a).
        assert "Ya existe un privilegio con esta clave." in body["clave"]

    def test_create_with_duplicate_clave_lowercase_normalizes_and_fails(self, api_client_admin):
        """La unicidad se valida después del .upper(), así que 'dupl' también choca con 'DUPL'."""
        PrivilegioFactory(clave="DUPL2")
        payload = {"clave": "dupl2", "nombre": "Otro"}
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "clave" in response.json()

    def test_patch_same_clave_does_not_collide_with_self(self, api_client_admin):
        """Al editar sin cambiar la clave, no debe chocar contra el propio registro."""
        priv = PrivilegioFactory(clave="SELF001", nombre="Original")
        response = api_client_admin.patch(
            f"{ENDPOINT}{priv.id}/",
            {"clave": "SELF001", "nombre": "Editado"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK, response.content
        priv.refresh_from_db()
        assert priv.nombre == "Editado"

    def test_create_with_short_clave_fails(self, api_client_admin):
        payload = {"clave": "AB", "nombre": "Algo"}
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "clave" in response.json()

    def test_patch_updates_partial(self, api_client_admin):
        priv = PrivilegioFactory(clave="EDIT001", nombre="Editar", base=False, orden=50)
        response = api_client_admin.patch(
            f"{ENDPOINT}{priv.id}/",
            {"nombre": "Editar registro", "base": True},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        priv.refresh_from_db()
        assert priv.nombre == "Editar registro"
        assert priv.base is True
        assert priv.orden == 50  # no se tocó

    def test_destroy_removes(self, api_client_admin):
        priv = PrivilegioFactory(clave="BORR001")
        response = api_client_admin.delete(f"{ENDPOINT}{priv.id}/")
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not Privilegio.objects.filter(id=priv.id).exists()


# ---------------------------------------------------------------------------
# View de pantalla (HTML, no DRF)
# ---------------------------------------------------------------------------


PANTALLA_URL = "/seguridad/privilegios/"


@pytest.mark.django_db
class TestPrivilegiosListView:
    def test_anonymous_redirects_or_forbidden(self, api_client):
        """Sin sesión, el decorador @require_privilegio debe rechazar acceso."""
        response = api_client.get(PANTALLA_URL)
        assert response.status_code in (
            status.HTTP_302_FOUND,
            status.HTTP_403_FORBIDDEN,
        )

    def test_superuser_gets_200_with_template(self, api_client_admin):
        """Superuser pasa el bypass de privilegios y renderiza el template."""
        response = api_client_admin.get(PANTALLA_URL)
        assert response.status_code == status.HTTP_200_OK
        content = response.content.decode("utf-8")
        assert "Privilegios" in content
        assert 'id="pr-grid"' in content
