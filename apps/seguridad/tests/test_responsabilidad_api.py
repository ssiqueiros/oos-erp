"""Tests del Centro de comando de Responsabilidades — Vista A (épica 1.9).

Cobertura:
  - Serializer: validate_nombre (strip + min 3 + unicidad case-insensitive),
    validate_orden (1-99 + unicidad), validate_descripcion/icono (strip).
  - ViewSet: list (con counts annotated), retrieve, create, partial_update.
  - Borrado: bloqueado si tiene usuarios asignados; permitido si tiene menús
    pero sin usuarios (cascada manual).
  - Permisos: anónimo → 403, superuser → OK.
  - Filtros: ?activo=, ?search=, ?ordering=.
  - View HTML: anon → 403/302, superuser → 200 con shell.
"""

from django.contrib.auth import get_user_model

import pytest
from rest_framework import status

from apps.seguridad.api.serializers import ResponsabilidadSerializer
from apps.seguridad.models import Menu, MenuPrograma, Responsabilidad, ResponsabilidadUsuario
from apps.seguridad.tests.factories import ProgramaFactory, ResponsabilidadFactory

ENDPOINT = "/api/seguridad/responsabilidades/"

User = get_user_model()


# ---------------------------------------------------------------------------
# Serializer
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestResponsabilidadSerializer:
    def _payload(self, **overrides):
        data = {"nombre": "Compras", "orden": 40}
        data.update(overrides)
        return data

    def test_validate_nombre_strips(self):
        s = ResponsabilidadSerializer(data=self._payload(nombre="  Compras  "))
        assert s.is_valid(), s.errors
        assert s.validated_data["nombre"] == "Compras"

    def test_validate_nombre_min_length(self):
        s = ResponsabilidadSerializer(data=self._payload(nombre="AB"))
        assert not s.is_valid()
        assert "nombre" in s.errors

    def test_validate_nombre_unique_case_insensitive(self):
        ResponsabilidadFactory(nombre="Compras", orden=41)
        s = ResponsabilidadSerializer(data=self._payload(nombre="compras", orden=42))
        assert not s.is_valid()
        assert "nombre" in s.errors

    def test_validate_orden_out_of_range(self):
        s = ResponsabilidadSerializer(data=self._payload(orden=0))
        assert not s.is_valid()
        assert "orden" in s.errors

        s2 = ResponsabilidadSerializer(data=self._payload(orden=100))
        assert not s2.is_valid()
        assert "orden" in s2.errors

    def test_validate_orden_unique(self):
        ResponsabilidadFactory(nombre="Otra", orden=45)
        s = ResponsabilidadSerializer(data=self._payload(orden=45))
        assert not s.is_valid()
        assert "orden" in s.errors

    def test_validate_descripcion_strips(self):
        s = ResponsabilidadSerializer(data=self._payload(descripcion="  Texto  "))
        assert s.is_valid(), s.errors
        assert s.validated_data["descripcion"] == "Texto"

    def test_validate_icono_strips_and_optional(self):
        s = ResponsabilidadSerializer(data=self._payload(icono="  shield  "))
        assert s.is_valid(), s.errors
        assert s.validated_data["icono"] == "shield"

        s2 = ResponsabilidadSerializer(data=self._payload(icono=""))
        assert s2.is_valid(), s2.errors


# ---------------------------------------------------------------------------
# Permisos
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestResponsabilidadPermissions:
    def test_anonymous_get_returns_403(self, api_client):
        response = api_client.get(ENDPOINT)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_anonymous_post_returns_403(self, api_client):
        response = api_client.post(ENDPOINT, {"nombre": "X", "orden": 50})
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_superuser_can_list(self, api_client_admin):
        response = api_client_admin.get(ENDPOINT)
        assert response.status_code == status.HTTP_200_OK


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestResponsabilidadCRUD:
    def test_list_returns_paginated_with_counts(self, api_client_admin):
        ResponsabilidadFactory.create_batch(3)
        response = api_client_admin.get(ENDPOINT)
        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert "results" in body
        assert "count" in body
        assert body["count"] >= 3
        # Verifica que los counts derivados estén presentes en cada registro.
        item = body["results"][0]
        assert "menus_count" in item
        assert "programas_count" in item
        assert "usuarios_count" in item

    def test_list_filters_activo_true(self, api_client_admin):
        ResponsabilidadFactory(nombre="ActivaT", orden=51, activo=True)
        ResponsabilidadFactory(nombre="InactivaT", orden=52, activo=False)
        response = api_client_admin.get(ENDPOINT + "?activo=true")
        nombres = [item["nombre"] for item in response.json()["results"]]
        assert "ActivaT" in nombres
        assert "InactivaT" not in nombres

    def test_list_search_by_nombre(self, api_client_admin):
        ResponsabilidadFactory(nombre="Tesorería", orden=55)
        ResponsabilidadFactory(nombre="Cuentas por pagar", orden=56)
        response = api_client_admin.get(ENDPOINT + "?search=Tesor")
        nombres = [item["nombre"] for item in response.json()["results"]]
        assert "Tesorería" in nombres
        assert "Cuentas por pagar" not in nombres

    def test_list_ordering_by_orden(self, api_client_admin):
        Responsabilidad.objects.all().delete()
        ResponsabilidadFactory(nombre="A", orden=70)
        ResponsabilidadFactory(nombre="B", orden=60)
        ResponsabilidadFactory(nombre="C", orden=80)
        response = api_client_admin.get(ENDPOINT + "?ordering=orden")
        nombres = [item["nombre"] for item in response.json()["results"]]
        assert nombres == ["B", "A", "C"]

    def test_retrieve_returns_counts_zero_when_empty(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="Vacía", orden=57)
        response = api_client_admin.get(f"{ENDPOINT}{resp.id}/")
        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body["menus_count"] == 0
        assert body["programas_count"] == 0
        assert body["usuarios_count"] == 0

    def test_retrieve_returns_counts_with_data(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="ConDatos", orden=58)
        menu = Menu.objects.create(responsabilidad=resp, nombre="m1", etiqueta="m1", orden=1)
        prog = ProgramaFactory(clave="TST_PROG_R1")
        MenuPrograma.objects.create(menu=menu, programa=prog, etiqueta="p1", orden=1)
        user = User.objects.create_user(username="u_test_resp", password="x")
        ResponsabilidadUsuario.objects.create(responsabilidad=resp, usuario=user)
        response = api_client_admin.get(f"{ENDPOINT}{resp.id}/")
        body = response.json()
        assert body["menus_count"] == 1
        assert body["programas_count"] == 1
        assert body["usuarios_count"] == 1

    def test_create_with_valid_data(self, api_client_admin):
        payload = {
            "nombre": "  Mercadotecnia  ",
            "descripcion": "Marketing y promociones.",
            "orden": 65,
            "icono": "tag",
            "activo": True,
        }
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.content
        body = response.json()
        assert body["nombre"] == "Mercadotecnia"
        assert body["orden"] == 65
        assert body["icono"] == "tag"
        assert Responsabilidad.objects.filter(nombre="Mercadotecnia").exists()

    def test_create_with_duplicate_nombre_fails(self, api_client_admin):
        ResponsabilidadFactory(nombre="Logística", orden=66)
        payload = {"nombre": "logística", "orden": 67}
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "nombre" in response.json()

    def test_create_with_duplicate_orden_fails(self, api_client_admin):
        ResponsabilidadFactory(nombre="UnoOrden", orden=68)
        payload = {"nombre": "DosOrden", "orden": 68}
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "orden" in response.json()

    def test_patch_updates_partial(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="EditarMe", orden=71, icono="folder")
        response = api_client_admin.patch(
            f"{ENDPOINT}{resp.id}/",
            {"icono": "shield"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        resp.refresh_from_db()
        assert resp.icono == "shield"
        assert resp.nombre == "EditarMe"  # no se tocó

    def test_patch_same_nombre_does_not_collide_with_self(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="SelfNombre", orden=72)
        response = api_client_admin.patch(
            f"{ENDPOINT}{resp.id}/",
            {"nombre": "SelfNombre", "orden": 72},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK, response.content


# ---------------------------------------------------------------------------
# Borrado
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestResponsabilidadDelete:
    def test_destroy_without_users_removes(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="ParaBorrar", orden=73)
        response = api_client_admin.delete(f"{ENDPOINT}{resp.id}/")
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not Responsabilidad.objects.filter(id=resp.id).exists()

    def test_destroy_with_users_blocked(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="ConUsuarios", orden=74)
        user = User.objects.create_user(username="u_block_resp", password="x")
        ResponsabilidadUsuario.objects.create(responsabilidad=resp, usuario=user)

        response = api_client_admin.delete(f"{ENDPOINT}{resp.id}/")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        body = response.json()
        # Mensaje accionable en es-MX (memoria de errores específicos).
        assert "detail" in body
        assert "No se puede eliminar" in body["detail"]
        assert "ConUsuarios" in body["detail"]
        # La responsabilidad sigue existiendo.
        assert Responsabilidad.objects.filter(id=resp.id).exists()

    def test_destroy_with_menus_blocked(self, api_client_admin):
        """Política conservadora: tener menús bloquea el borrado (no hay cascada)."""
        resp = ResponsabilidadFactory(nombre="ConMenus", orden=75)
        menu = Menu.objects.create(
            responsabilidad=resp, nombre="m_block", etiqueta="m_block", orden=1
        )

        response = api_client_admin.delete(f"{ENDPOINT}{resp.id}/")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        body = response.json()
        assert "detail" in body
        assert "No se puede eliminar" in body["detail"]
        assert "ConMenus" in body["detail"]
        assert "menú" in body["detail"]
        # Responsabilidad y menú siguen existiendo.
        assert Responsabilidad.objects.filter(id=resp.id).exists()
        assert Menu.objects.filter(id=menu.id).exists()

    def test_destroy_with_programas_blocked(self, api_client_admin):
        """Tener programas asignados (MenuPrograma) también bloquea el borrado."""
        resp = ResponsabilidadFactory(nombre="ConProgs", orden=76)
        menu = Menu.objects.create(
            responsabilidad=resp, nombre="m_block_prog", etiqueta="m", orden=1
        )
        prog = ProgramaFactory(clave="TST_PROG_BLOCK")
        mp = MenuPrograma.objects.create(menu=menu, programa=prog, etiqueta="p", orden=1)

        response = api_client_admin.delete(f"{ENDPOINT}{resp.id}/")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        body = response.json()
        assert "detail" in body
        # Menciona ambos: menú y programa asignado.
        assert "menú" in body["detail"]
        assert "programa" in body["detail"]
        assert Responsabilidad.objects.filter(id=resp.id).exists()
        assert MenuPrograma.objects.filter(id=mp.id).exists()

    def test_destroy_blocked_lists_all_blockers(self, api_client_admin):
        """Si tiene usuarios + menús + programas, el mensaje los incluye a todos."""
        resp = ResponsabilidadFactory(nombre="ConTodo", orden=77)
        user = User.objects.create_user(username="u_block_all", password="x")
        ResponsabilidadUsuario.objects.create(responsabilidad=resp, usuario=user)
        menu = Menu.objects.create(responsabilidad=resp, nombre="m_all", etiqueta="m", orden=1)
        prog = ProgramaFactory(clave="TST_PROG_ALL")
        MenuPrograma.objects.create(menu=menu, programa=prog, etiqueta="p", orden=1)

        response = api_client_admin.delete(f"{ENDPOINT}{resp.id}/")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        detalle = response.json()["detail"]
        assert "usuario" in detalle
        assert "menú" in detalle
        assert "programa" in detalle


# ---------------------------------------------------------------------------
# View de pantalla (HTML, no DRF)
# ---------------------------------------------------------------------------


PANTALLA_URL = "/seguridad/responsabilidades/"


@pytest.mark.django_db
class TestResponsabilidadesListView:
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
        assert "Responsabilidades" in content
        assert 'id="rs-grid"' in content
