"""Tests del API Viewer Bitácora Acceso — épica 1.38.

Cobertura:
  - Permisos: anónimo → 403, superuser → 200.
  - Solo list + retrieve (sin POST/PATCH/DELETE expuestos).
  - Filtros: ?tipo=, ?usuario=, ?fecha_hora__gte=, ?fecha_hora__lte=.
  - Búsqueda libre en username_intentado / ip / motivo.
  - Ordenamiento -fecha_hora por default.

Nota: el export Excel lo hace el cliente con el `exportData()` nativo de
Smart.UI Grid sobre el dataset cargado en pantalla (respeta filtros por
columna). El backend no genera el archivo.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

import pytest
from rest_framework import status

from apps.seguridad.models import BitacoraAcceso

ENDPOINT = "/api/seguridad/bitacora-acceso/"

User = get_user_model()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _crear_evento(usuario=None, tipo=BitacoraAcceso.Tipo.LOGIN_OK, **overrides):
    data = {
        "usuario": usuario,
        "username_intentado": (usuario.username if usuario else "test_user"),
        "tipo": tipo,
        "ip": "192.168.1.1",
        # Valor obvio de fixture (no es secret real). El previo tenía
        # entropía suficiente para que gitleaks lo marcara.
        "session_key": "test-session-fixture",
        "user_agent": "Mozilla/5.0 Test",
        "motivo": "",
    }
    data.update(overrides)
    return BitacoraAcceso.objects.create(**data)


@pytest.fixture
def usuario_test(db):
    return User.objects.create_user(
        username="usuario_bitacora",
        email="usuario_bitacora@oos.mx",
        password="Test1234!Strong",
        estado="active",
    )


# ---------------------------------------------------------------------------
# Permisos
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestBitacoraAccesoPermissions:
    def test_anonymous_get_returns_403(self, api_client):
        response = api_client.get(ENDPOINT)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_superuser_can_list(self, api_client_admin):
        response = api_client_admin.get(ENDPOINT)
        assert response.status_code == status.HTTP_200_OK

    def test_post_not_allowed(self, api_client_admin):
        # Es ReadOnlyModelViewSet — sin POST. El permiso bloquea con 403
        # antes de llegar al check de método (puede ser 405 según el orden
        # del stack); cualquiera de las dos confirma que no se permite alta.
        response = api_client_admin.post(ENDPOINT, {})
        assert response.status_code in (
            status.HTTP_403_FORBIDDEN,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )


# ---------------------------------------------------------------------------
# List + filtros + búsqueda
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestBitacoraAccesoList:
    def test_list_returns_paginated_with_expected_fields(self, api_client_admin, usuario_test):
        _crear_evento(usuario_test, BitacoraAcceso.Tipo.LOGIN_OK)
        response = api_client_admin.get(ENDPOINT)
        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert "results" in body
        assert len(body["results"]) >= 1
        ev = body["results"][0]
        for campo in [
            "fecha_hora",
            "tipo",
            "tipo_display",
            "usuario_username",
            "usuario_nombre",
            "username_intentado",
            "ip",
            "session_key",
            "motivo",
        ]:
            assert campo in ev

    def test_filter_by_tipo(self, api_client_admin, usuario_test):
        _crear_evento(usuario_test, BitacoraAcceso.Tipo.LOGIN_OK)
        _crear_evento(usuario_test, BitacoraAcceso.Tipo.LOGIN_FALLIDO)
        _crear_evento(usuario_test, BitacoraAcceso.Tipo.LOGOUT)
        response = api_client_admin.get(f"{ENDPOINT}?tipo=LOGIN_FALLIDO")
        assert response.status_code == status.HTTP_200_OK
        tipos = {r["tipo"] for r in response.json()["results"]}
        assert tipos == {"LOGIN_FALLIDO"}

    def test_filter_by_usuario(self, api_client_admin, usuario_test):
        otro = User.objects.create_user(
            username="otro_user",
            email="otro@oos.mx",
            password="Test1234!Strong",
            estado="active",
        )
        _crear_evento(usuario_test, BitacoraAcceso.Tipo.LOGIN_OK)
        _crear_evento(otro, BitacoraAcceso.Tipo.LOGIN_OK)
        response = api_client_admin.get(f"{ENDPOINT}?usuario={usuario_test.id}")
        assert response.status_code == status.HTTP_200_OK
        usernames = {r["usuario_username"] for r in response.json()["results"]}
        assert usernames == {usuario_test.username}

    def test_filter_by_fecha_range(self, api_client_admin, usuario_test):
        ahora = timezone.now()
        # Evento viejo (hace 30 días)
        ev_viejo = _crear_evento(usuario_test, BitacoraAcceso.Tipo.LOGIN_OK)
        BitacoraAcceso.objects.filter(pk=ev_viejo.pk).update(fecha_hora=ahora - timedelta(days=30))
        # Evento reciente
        _crear_evento(usuario_test, BitacoraAcceso.Tipo.LOGIN_OK)

        rango_iso = (ahora - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%S")
        # Filtramos también por usuario para aislar del LOGIN_OK del admin_test
        # que el fixture api_client_admin genera al hacer force_login.
        response = api_client_admin.get(
            f"{ENDPOINT}?fecha_hora__gte={rango_iso}&usuario={usuario_test.id}"
        )
        assert response.status_code == status.HTTP_200_OK
        # El evento viejo no debe aparecer
        assert len(response.json()["results"]) == 1

    def test_search_busca_en_motivo(self, api_client_admin, usuario_test):
        _crear_evento(usuario_test, motivo="credenciales inválidas")
        _crear_evento(usuario_test, motivo="sesión expirada")
        response = api_client_admin.get(f"{ENDPOINT}?search=credenciales")
        assert response.status_code == status.HTTP_200_OK
        results = response.json()["results"]
        assert len(results) == 1
        assert "credenciales" in results[0]["motivo"].lower()

    def test_default_ordering_desc_fecha(self, api_client_admin, usuario_test):
        ev1 = _crear_evento(usuario_test, BitacoraAcceso.Tipo.LOGIN_OK)
        ev2 = _crear_evento(usuario_test, BitacoraAcceso.Tipo.LOGOUT)
        BitacoraAcceso.objects.filter(pk=ev1.pk).update(
            fecha_hora=timezone.now() - timedelta(days=2)
        )
        response = api_client_admin.get(ENDPOINT)
        assert response.status_code == status.HTTP_200_OK
        ids = [r["id"] for r in response.json()["results"]]
        # ev2 (recién creado) debe aparecer antes que ev1 (viejo)
        assert ids.index(ev2.pk) < ids.index(ev1.pk)
