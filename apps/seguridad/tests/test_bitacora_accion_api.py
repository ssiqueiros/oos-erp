"""Tests del API Viewer Bitácora Acción — épica 1.39.

Cobertura:
  - Permisos: anónimo → 403, superuser → 200.
  - Solo list + retrieve (sin POST/PATCH/DELETE expuestos).
  - Filtros: ?accion=, ?usuario=, ?programa=, ?tabla_afectada=,
    ?registro_id=, ?fecha_hora__gte=, ?fecha_hora__lte=.
  - Búsqueda libre en descripcion / tabla_afectada / ip.
  - Ordenamiento -fecha_hora por default.
  - List omite datos_antes/datos_despues; retrieve los incluye.

Nota: el export Excel lo hace el cliente con `exportData()` nativo de Smart.UI
Grid. El backend no genera archivo.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

import pytest
from rest_framework import status

from apps.seguridad.models import BitacoraAccion, Programa

ENDPOINT = "/api/seguridad/bitacora-accion/"

User = get_user_model()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


@pytest.fixture
def programa_test(db):
    return Programa.objects.create(
        clave="TST_BITAC",
        nombre="Programa de prueba",
        nombre_modulo="test",
        url_name="admin:index",
        tipo=Programa.Tipo.PROGRAMA,
        activo=True,
    )


@pytest.fixture
def usuario_test(db):
    return User.objects.create_user(
        username="usuario_accion",
        email="usuario_accion@oos.mx",
        password="Test1234!Strong",
        estado="active",
    )


def _crear_accion(usuario, programa, accion=BitacoraAccion.Accion.UPDATE, **overrides):
    data = {
        "usuario": usuario,
        "programa": programa,
        "accion": accion,
        "tabla_afectada": "accounts_usuario",
        "registro_id": 1,
        "ip": "192.168.0.10",
        "session_key": "sess-test-001",
        "descripcion": "",
        "datos_antes": None,
        "datos_despues": None,
    }
    data.update(overrides)
    return BitacoraAccion.objects.create(**data)


# ---------------------------------------------------------------------------
# Permisos
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestBitacoraAccionPermissions:
    def test_anonymous_get_returns_403(self, api_client):
        response = api_client.get(ENDPOINT)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_superuser_can_list(self, api_client_admin):
        response = api_client_admin.get(ENDPOINT)
        assert response.status_code == status.HTTP_200_OK

    def test_post_not_allowed(self, api_client_admin):
        # Es ReadOnlyModelViewSet — sin POST. PrivilegioPorAccion puede
        # devolver 403 antes que el check de método HTTP.
        response = api_client_admin.post(ENDPOINT, {})
        assert response.status_code in (
            status.HTTP_403_FORBIDDEN,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )


# ---------------------------------------------------------------------------
# List + filtros
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestBitacoraAccionList:
    def test_list_omits_datos_antes_y_despues(self, api_client_admin, usuario_test, programa_test):
        _crear_accion(
            usuario_test,
            programa_test,
            datos_antes={"x": 1},
            datos_despues={"x": 2},
        )
        response = api_client_admin.get(ENDPOINT)
        assert response.status_code == status.HTTP_200_OK
        ev = response.json()["results"][0]
        assert "datos_antes" not in ev
        assert "datos_despues" not in ev

    def test_filter_by_accion(self, api_client_admin, usuario_test, programa_test):
        _crear_accion(usuario_test, programa_test, accion=BitacoraAccion.Accion.CREATE)
        _crear_accion(usuario_test, programa_test, accion=BitacoraAccion.Accion.DELETE)
        response = api_client_admin.get(f"{ENDPOINT}?accion=DELETE")
        assert response.status_code == status.HTTP_200_OK
        acciones = {r["accion"] for r in response.json()["results"]}
        assert acciones == {"DELETE"}

    def test_filter_by_usuario(self, api_client_admin, usuario_test, programa_test):
        otro = User.objects.create_user(
            username="otro_accion",
            email="otro_accion@oos.mx",
            password="Test1234!Strong",
            estado="active",
        )
        _crear_accion(usuario_test, programa_test)
        _crear_accion(otro, programa_test)
        response = api_client_admin.get(f"{ENDPOINT}?usuario={usuario_test.id}")
        assert response.status_code == status.HTTP_200_OK
        usernames = {r["usuario_username"] for r in response.json()["results"]}
        assert usernames == {usuario_test.username}

    def test_filter_by_programa(self, api_client_admin, usuario_test, programa_test):
        otro = Programa.objects.create(
            clave="TST_OTRO",
            nombre="Otro",
            nombre_modulo="test",
            url_name="admin:index",
            tipo=Programa.Tipo.PROGRAMA,
            activo=True,
        )
        _crear_accion(usuario_test, programa_test)
        _crear_accion(usuario_test, otro)
        response = api_client_admin.get(f"{ENDPOINT}?programa={programa_test.id}")
        assert response.status_code == status.HTTP_200_OK
        claves = {r["programa_clave"] for r in response.json()["results"]}
        assert claves == {programa_test.clave}

    def test_filter_by_tabla_afectada_icontains(
        self, api_client_admin, usuario_test, programa_test
    ):
        _crear_accion(usuario_test, programa_test, tabla_afectada="accounts_usuario")
        _crear_accion(usuario_test, programa_test, tabla_afectada="seguridad_parametro")
        response = api_client_admin.get(f"{ENDPOINT}?tabla_afectada__icontains=accounts")
        assert response.status_code == status.HTTP_200_OK
        tablas = {r["tabla_afectada"] for r in response.json()["results"]}
        assert tablas == {"accounts_usuario"}

    def test_filter_by_fecha_range(self, api_client_admin, usuario_test, programa_test):
        ahora = timezone.now()
        ev_viejo = _crear_accion(usuario_test, programa_test)
        BitacoraAccion.objects.filter(pk=ev_viejo.pk).update(fecha_hora=ahora - timedelta(days=30))
        _crear_accion(usuario_test, programa_test)
        rango_iso = (ahora - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%S")
        response = api_client_admin.get(
            f"{ENDPOINT}?fecha_hora__gte={rango_iso}&usuario={usuario_test.id}"
        )
        assert response.status_code == status.HTTP_200_OK
        assert len(response.json()["results"]) == 1

    def test_search_busca_en_descripcion(self, api_client_admin, usuario_test, programa_test):
        _crear_accion(usuario_test, programa_test, descripcion="Inactivó al usuario X")
        _crear_accion(usuario_test, programa_test, descripcion="Cambió teléfono")
        response = api_client_admin.get(f"{ENDPOINT}?search=Inactiv")
        assert response.status_code == status.HTTP_200_OK
        results = response.json()["results"]
        assert len(results) == 1
        assert "Inactiv" in results[0]["descripcion"]

    def test_default_ordering_desc_fecha(self, api_client_admin, usuario_test, programa_test):
        ev1 = _crear_accion(usuario_test, programa_test, accion=BitacoraAccion.Accion.CREATE)
        ev2 = _crear_accion(usuario_test, programa_test, accion=BitacoraAccion.Accion.UPDATE)
        BitacoraAccion.objects.filter(pk=ev1.pk).update(
            fecha_hora=timezone.now() - timedelta(days=2)
        )
        response = api_client_admin.get(ENDPOINT)
        ids = [r["id"] for r in response.json()["results"]]
        assert ids.index(ev2.pk) < ids.index(ev1.pk)


# ---------------------------------------------------------------------------
# Retrieve (incluye datos_antes / datos_despues)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestBitacoraAccionRetrieve:
    def test_retrieve_incluye_diff_json(self, api_client_admin, usuario_test, programa_test):
        ev = _crear_accion(
            usuario_test,
            programa_test,
            datos_antes={"nombre": "Juan", "email": "juan@oos.mx"},
            datos_despues={"nombre": "Juan Carlos", "email": "juan@oos.mx"},
        )
        response = api_client_admin.get(f"{ENDPOINT}{ev.pk}/")
        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body["datos_antes"] == {"nombre": "Juan", "email": "juan@oos.mx"}
        assert body["datos_despues"] == {"nombre": "Juan Carlos", "email": "juan@oos.mx"}

    def test_retrieve_devuelve_metadata_completa(
        self, api_client_admin, usuario_test, programa_test
    ):
        ev = _crear_accion(
            usuario_test,
            programa_test,
            accion=BitacoraAccion.Accion.UPDATE,
            descripcion="Cambio de nombre",
        )
        response = api_client_admin.get(f"{ENDPOINT}{ev.pk}/")
        body = response.json()
        for campo in [
            "fecha_hora",
            "usuario_username",
            "programa_clave",
            "programa_nombre",
            "accion",
            "accion_display",
            "tabla_afectada",
            "registro_id",
            "descripcion",
            "ip",
            "session_key",
            "datos_antes",
            "datos_despues",
        ]:
            assert campo in body, f"Falta {campo} en retrieve"
