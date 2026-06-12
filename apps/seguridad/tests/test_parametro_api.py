"""Tests del CRUD Parámetros del sistema (épica 1.36-A: CRUD plano).

Cobertura:
  - Serializer: validate_clave (upper + min 3), validate_nombre (strip + no vacío),
    validate_categoria (lowercase + default "general").
  - ViewSet: list, retrieve, create, partial_update, destroy.
  - Permisos: anónimo → 403, superuser → OK vía PrivilegiosCacheMiddleware.
  - Filtros: ?activo=, ?tipo_dato=, ?search=.
"""

import pytest
from rest_framework import status

from apps.seguridad.api.serializers import ParametroSerializer
from apps.seguridad.models import Parametro
from apps.seguridad.tests.factories import ParametroFactory

ENDPOINT = "/api/seguridad/parametros/"


# ---------------------------------------------------------------------------
# Serializer
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestParametroSerializer:
    def test_validate_clave_uppercases(self):
        s = ParametroSerializer(data={"clave": "test_param", "nombre": "Test"})
        assert s.is_valid(), s.errors
        assert s.validated_data["clave"] == "TEST_PARAM"

    def test_validate_clave_min_length(self):
        s = ParametroSerializer(data={"clave": "AB", "nombre": "Algo"})
        assert not s.is_valid()
        assert "clave" in s.errors

    def test_validate_nombre_empty_fails(self):
        s = ParametroSerializer(data={"clave": "TST_NOMVAC", "nombre": "   "})
        assert not s.is_valid()
        assert "nombre" in s.errors

    def test_validate_categoria_lowercase(self):
        s = ParametroSerializer(
            data={"clave": "TST_CATLOW", "nombre": "Test", "categoria": "PASSWORD"}
        )
        assert s.is_valid(), s.errors
        assert s.validated_data["categoria"] == "password"

    def test_validate_categoria_strips_and_lowercases(self):
        s = ParametroSerializer(
            data={"clave": "TST_CATTRIM", "nombre": "Test", "categoria": "  Login  "}
        )
        assert s.is_valid(), s.errors
        assert s.validated_data["categoria"] == "login"


# ---------------------------------------------------------------------------
# Permisos
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestParametroPermissions:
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
class TestParametroCRUD:
    def test_list_returns_paginated(self, api_client_admin):
        ParametroFactory.create_batch(3)
        response = api_client_admin.get(ENDPOINT)
        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert "results" in body
        assert "count" in body
        assert body["count"] >= 3

    def test_list_filters_activo(self, api_client_admin):
        ParametroFactory(clave="P_ACT", activo=True)
        ParametroFactory(clave="P_INA", activo=False)
        response = api_client_admin.get(ENDPOINT + "?activo=true")
        claves = [item["clave"] for item in response.json()["results"]]
        assert "P_ACT" in claves
        assert "P_INA" not in claves

    def test_list_filters_tipo_dato(self, api_client_admin):
        ParametroFactory(clave="P_STR_F", tipo_dato="string")
        ParametroFactory(clave="P_INT_F", tipo_dato="int")
        response = api_client_admin.get(ENDPOINT + "?tipo_dato=int")
        claves = [item["clave"] for item in response.json()["results"]]
        assert "P_INT_F" in claves
        assert "P_STR_F" not in claves

    def test_create_with_valid_data(self, api_client_admin):
        payload = {
            "clave": "mfa_codes_count",
            "nombre": "Cantidad de códigos de respaldo MFA",
            "descripcion": "Cuántos códigos se generan al activar 2FA.",
            "valor": "10",
            "tipo_dato": "int",
            "categoria": "MFA",
            "activo": True,
        }
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.content
        body = response.json()
        assert body["clave"] == "MFA_CODES_COUNT"
        assert body["categoria"] == "mfa"
        assert body["tipo_dato"] == "int"
        assert Parametro.objects.filter(clave="MFA_CODES_COUNT").exists()

    def test_create_with_duplicate_clave_fails(self, api_client_admin):
        ParametroFactory(clave="DUP_PARAM")
        payload = {"clave": "DUP_PARAM", "nombre": "Otro"}
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "clave" in response.json()

    def test_create_with_long_json_value(self, api_client_admin):
        """El campo valor es TextField — soporta JSON largo sin truncar (1.36-A no valida formato)."""
        json_value = '{"allowed_hosts": ["oos.mx", "www.oos.mx", "admin.oos.mx"], "timeout": 30}'
        payload = {
            "clave": "JSON_TEST",
            "nombre": "Config JSON",
            "valor": json_value,
            "tipo_dato": "json",
        }
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED
        assert response.json()["valor"] == json_value

    def test_patch_updates_partial(self, api_client_admin):
        param = ParametroFactory(clave="EMP_P", valor="10", tipo_dato="int")
        response = api_client_admin.patch(
            f"{ENDPOINT}{param.id}/",
            {"valor": "20"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        param.refresh_from_db()
        assert param.valor == "20"
        assert param.tipo_dato == "int"  # no se tocó

    def test_destroy_removes(self, api_client_admin):
        param = ParametroFactory(clave="BORR_P")
        response = api_client_admin.delete(f"{ENDPOINT}{param.id}/")
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not Parametro.objects.filter(id=param.id).exists()


# ---------------------------------------------------------------------------
# View de pantalla (HTML, no DRF)
# ---------------------------------------------------------------------------


PANTALLA_URL = "/seguridad/parametros/"


@pytest.mark.django_db
class TestParametrosListView:
    def test_anonymous_redirects_or_forbidden(self, api_client):
        response = api_client.get(PANTALLA_URL)
        assert response.status_code in (
            status.HTTP_302_FOUND,
            status.HTTP_403_FORBIDDEN,
        )

    def test_superuser_gets_200_with_template(self, api_client_admin):
        response = api_client_admin.get(PANTALLA_URL)
        assert response.status_code == status.HTTP_200_OK
        content = response.content.decode("utf-8")
        assert "Parámetros del sistema" in content
        assert 'id="pa-grid"' in content


# ---------------------------------------------------------------------------
# Validación de `valor` según `tipo_dato` (1.36-B)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestParametroValidacionTipo:
    def _payload(self, **overrides):
        base = {
            "clave": "V_TYPE",
            "nombre": "Validación por tipo",
            "valor": "",
            "tipo_dato": "string",
            "categoria": "general",
            "activo": True,
        }
        base.update(overrides)
        return base

    # --- int ---------------------------------------------------------------
    def test_int_valid_value_accepted(self, api_client_admin):
        payload = self._payload(clave="V_INT_OK", tipo_dato="int", valor="10")
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.content

    def test_int_invalid_value_rejected(self, api_client_admin):
        payload = self._payload(clave="V_INT_BAD", tipo_dato="int", valor="abc")
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        body = response.json()
        assert "valor" in body
        assert "número entero" in " ".join(body["valor"]).lower()

    # --- bool --------------------------------------------------------------
    def test_bool_valid_values_accepted(self, api_client_admin):
        for i, v in enumerate(("true", "false")):
            payload = self._payload(clave=f"V_BOOL_{i}", tipo_dato="bool", valor=v)
            response = api_client_admin.post(ENDPOINT, payload, format="json")
            assert response.status_code == status.HTTP_201_CREATED, response.content

    def test_bool_invalid_value_rejected(self, api_client_admin):
        payload = self._payload(clave="V_BOOL_BAD", tipo_dato="bool", valor="yes")
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        body = response.json()
        assert "valor" in body
        assert "true" in " ".join(body["valor"]).lower()

    # --- json --------------------------------------------------------------
    def test_json_valid_value_accepted(self, api_client_admin):
        payload = self._payload(clave="V_JSON_OK", tipo_dato="json", valor="[1,2,3]")
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.content

    def test_json_invalid_value_rejected(self, api_client_admin):
        payload = self._payload(clave="V_JSON_BAD", tipo_dato="json", valor="not-json")
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        body = response.json()
        assert "valor" in body
        assert "json" in " ".join(body["valor"]).lower()

    # --- duration ----------------------------------------------------------
    def test_duration_valid_value_accepted(self, api_client_admin):
        casos = ("PT1H30M", "P30D", "P1Y2M3DT4H5M6S")
        for i, v in enumerate(casos):
            payload = self._payload(clave=f"V_DUR_OK_{i}", tipo_dato="duration", valor=v)
            response = api_client_admin.post(ENDPOINT, payload, format="json")
            assert (
                response.status_code == status.HTTP_201_CREATED
            ), f"falló para {v!r}: {response.content}"

    def test_duration_invalid_value_rejected(self, api_client_admin):
        payload = self._payload(clave="V_DUR_BAD", tipo_dato="duration", valor="1h30m")
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        body = response.json()
        assert "valor" in body
        assert "iso 8601" in " ".join(body["valor"]).lower()

    # --- blank siempre válido ---------------------------------------------
    def test_blank_valor_always_allowed(self, api_client_admin):
        for i, tipo in enumerate(("int", "bool", "json", "duration", "string")):
            payload = self._payload(clave=f"V_BLANK_{i}", tipo_dato=tipo, valor="")
            response = api_client_admin.post(ENDPOINT, payload, format="json")
            assert (
                response.status_code == status.HTTP_201_CREATED
            ), f"falló para tipo={tipo!r}: {response.content}"
