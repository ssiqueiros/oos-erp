"""Tests unitarios del permission class PrivilegioPorAccion.

Cubre el mapeo de acciones DRF estándar y el mapeo extra que puede
declarar un ViewSet vía `privilegio_por_accion_extra` para sus @action custom.
"""

from types import SimpleNamespace

import pytest

from apps.seguridad.permissions import PrivilegioPorAccion


class _PrivilegiosCacheStub:
    """Sustituto del PrivilegiosCacheMiddleware.cache para tests.

    Registra cada llamada a `tiene()` para que el test pueda
    aseverar el privilegio_clave con el que se invocó.
    """

    def __init__(self, *, resultado: bool = True):
        self.resultado = resultado
        self.llamadas: list[tuple[str, str, str | None]] = []

    def tiene(self, programa_clave: str, privilegio_clave: str, responsabilidad) -> bool:
        self.llamadas.append((programa_clave, privilegio_clave, responsabilidad))
        return self.resultado


def _make_request(cache: _PrivilegiosCacheStub | None, authenticated: bool = True):
    return SimpleNamespace(
        user=SimpleNamespace(is_authenticated=authenticated),
        privilegios=cache,
        session={},
    )


def _make_view(*, action: str, programa_clave: str | None, extra: dict | None = None):
    view = SimpleNamespace(action=action, programa_clave=programa_clave)
    if extra is not None:
        view.privilegio_por_accion_extra = extra
    return view


@pytest.fixture
def permission():
    return PrivilegioPorAccion()


@pytest.fixture(autouse=True)
def _mock_resolver(monkeypatch):
    """Evita que `resolver_responsabilidad_activa` toque la BD en estos tests unitarios."""
    monkeypatch.setattr(
        "apps.seguridad.permissions.resolver_responsabilidad_activa",
        lambda request, programa_clave: None,
    )


class TestPrivilegioPorAccionStandard:
    def test_anonymous_returns_false(self, permission):
        cache = _PrivilegiosCacheStub()
        request = _make_request(cache, authenticated=False)
        view = _make_view(action="list", programa_clave="SEG_TEST")
        assert permission.has_permission(request, view) is False
        assert cache.llamadas == []

    def test_sin_programa_clave_returns_false(self, permission):
        cache = _PrivilegiosCacheStub()
        request = _make_request(cache)
        view = _make_view(action="list", programa_clave=None)
        assert permission.has_permission(request, view) is False
        assert cache.llamadas == []

    def test_accion_estandar_mapea_a_privilegio_correcto(self, permission):
        cases = [
            ("list", "CONS"),
            ("retrieve", "CONS"),
            ("create", "ALTA"),
            ("update", "MOD"),
            ("partial_update", "MOD"),
            ("destroy", "DEL"),
        ]
        for action, esperado in cases:
            cache = _PrivilegiosCacheStub(resultado=True)
            request = _make_request(cache)
            view = _make_view(action=action, programa_clave="SEG_TEST")
            assert permission.has_permission(request, view) is True
            assert cache.llamadas[0][1] == esperado, f"Acción {action!r} debe pedir {esperado!r}"

    def test_accion_custom_sin_mapeo_rechaza(self, permission):
        """Sin `privilegio_por_accion_extra`, una @action custom se rechaza."""
        cache = _PrivilegiosCacheStub()
        request = _make_request(cache)
        view = _make_view(action="inactivar", programa_clave="SEG_TEST")
        assert permission.has_permission(request, view) is False
        assert cache.llamadas == []


class TestPrivilegioPorAccionExtra:
    def test_extra_mapea_accion_custom(self, permission):
        cache = _PrivilegiosCacheStub(resultado=True)
        request = _make_request(cache)
        view = _make_view(
            action="inactivar",
            programa_clave="SEG_USUARIOS_LIST",
            extra={"inactivar": "DEL", "reactivar": "MOD"},
        )
        assert permission.has_permission(request, view) is True
        assert cache.llamadas[0] == ("SEG_USUARIOS_LIST", "DEL", None)

    def test_extra_no_pisa_mapeo_estandar(self, permission):
        """Si la acción es estándar, gana el mapeo estándar (no el extra)."""
        cache = _PrivilegiosCacheStub(resultado=True)
        request = _make_request(cache)
        view = _make_view(
            action="list",
            programa_clave="SEG_TEST",
            extra={"list": "DEL"},  # intento malicioso de pisar
        )
        assert permission.has_permission(request, view) is True
        assert cache.llamadas[0][1] == "CONS"

    def test_extra_vacio_o_none_no_rompe(self, permission):
        cache = _PrivilegiosCacheStub(resultado=True)
        request = _make_request(cache)
        view = _make_view(action="list", programa_clave="SEG_TEST", extra={})
        assert permission.has_permission(request, view) is True

    def test_accion_no_listada_en_extra_rechaza(self, permission):
        cache = _PrivilegiosCacheStub()
        request = _make_request(cache)
        view = _make_view(
            action="otra_accion",
            programa_clave="SEG_USUARIOS_LIST",
            extra={"inactivar": "DEL"},
        )
        assert permission.has_permission(request, view) is False
        assert cache.llamadas == []
