"""Tests de aislamiento multi-empresa (regla de oro de OOS 2.0).

Un usuario de la empresa A NUNCA debe ver ni administrar datos de la
empresa B, ni vía listado, ni por detalle, ni creando registros a nombre
de otra empresa. Los superusuarios del producto ven todo.
"""

from django.contrib.auth import get_user_model

import pytest
from rest_framework import status

from apps.generales.tests.factories import EmpresaFactory, SucursalFactory
from apps.seguridad.models import (
    PrivilegioPrograma,
    Programa,
    ResponsabilidadUsuario,
    ResponsabilidadUsuarioPrivilegio,
)
from apps.seguridad.tests.factories import ResponsabilidadFactory

User = get_user_model()

EMPRESAS_URL = "/api/generales/empresas/"
SUCURSALES_URL = "/api/generales/sucursales/"


def _otorgar_programa(usuario, programa_clave, privilegios_base, claves=("CONS", "ALTA", "MOD")):
    """Otorga al usuario los privilegios dados sobre un programa vía RBAC real.

    La Responsabilidad debe llamarse igual que el `nombre_modulo` del Programa:
    `resolver_responsabilidad_activa()` usa ese nombre como fallback para
    determinar la responsabilidad activa del request.
    """
    programa, _ = Programa.objects.get_or_create(
        clave=programa_clave,
        defaults={
            "nombre": programa_clave.replace("_", " ").title(),
            "nombre_modulo": "Generales",
            "url_name": programa_clave.lower(),
            "tipo": Programa.Tipo.PROGRAMA,
            "activo": True,
        },
    )
    resp = ResponsabilidadFactory(nombre=programa.nombre_modulo)
    ru, _ = ResponsabilidadUsuario.objects.get_or_create(usuario=usuario, responsabilidad=resp)
    for clave in claves:
        pp, _ = PrivilegioPrograma.objects.get_or_create(
            programa=programa, privilegio=privilegios_base[clave]
        )
        ResponsabilidadUsuarioPrivilegio.objects.create(
            responsabilidad_usuario=ru, privilegio_programa=pp
        )
    return programa


@pytest.fixture
def escenario_dos_empresas(db, privilegios_base):
    """Dos empresas con una sucursal cada una y un usuario normal por empresa."""
    empresa_a = EmpresaFactory(clave="EMPA", razon_social="Empresa A SA de CV")
    empresa_b = EmpresaFactory(clave="EMPB", razon_social="Empresa B SA de CV")
    sucursal_a = SucursalFactory(empresa=empresa_a, clave="MATRIZ", nombre="Matriz A")
    sucursal_b = SucursalFactory(empresa=empresa_b, clave="MATRIZ", nombre="Matriz B")

    usuario_a = User.objects.create_user(
        username="usuario_empresa_a", password="Test1234!Strong", estado="active"
    )
    usuario_a.empresa = empresa_a
    usuario_a.save()
    _otorgar_programa(usuario_a, "GEN_EMPRESAS_LIST", privilegios_base)
    _otorgar_programa(usuario_a, "GEN_SUCURSALES_LIST", privilegios_base)

    return {
        "empresa_a": empresa_a,
        "empresa_b": empresa_b,
        "sucursal_a": sucursal_a,
        "sucursal_b": sucursal_b,
        "usuario_a": usuario_a,
    }


class TestAislamientoSucursales:
    def test_usuario_solo_lista_sucursales_de_su_empresa(self, api_client, escenario_dos_empresas):
        esc = escenario_dos_empresas
        api_client.force_login(esc["usuario_a"])
        body = api_client.get(SUCURSALES_URL).json()
        ids = [s["id"] for s in body["results"]]
        assert esc["sucursal_a"].id in ids
        assert esc["sucursal_b"].id not in ids

    def test_detalle_de_sucursal_ajena_retorna_404(self, api_client, escenario_dos_empresas):
        esc = escenario_dos_empresas
        api_client.force_login(esc["usuario_a"])
        resp = api_client.get(f"{SUCURSALES_URL}{esc['sucursal_b'].id}/")
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    def test_no_puede_crear_sucursal_de_otra_empresa(self, api_client, escenario_dos_empresas):
        esc = escenario_dos_empresas
        api_client.force_login(esc["usuario_a"])
        resp = api_client.post(
            SUCURSALES_URL,
            {"empresa": esc["empresa_b"].id, "clave": "INTRUSA", "nombre": "No debería existir"},
            format="json",
        )
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert "empresa" in resp.json()

    def test_si_puede_crear_sucursal_de_su_empresa(self, api_client, escenario_dos_empresas):
        esc = escenario_dos_empresas
        api_client.force_login(esc["usuario_a"])
        resp = api_client.post(
            SUCURSALES_URL,
            {"empresa": esc["empresa_a"].id, "clave": "SUC2", "nombre": "Segunda sucursal"},
            format="json",
        )
        assert resp.status_code == status.HTTP_201_CREATED


class TestAislamientoEmpresas:
    def test_usuario_solo_ve_su_empresa(self, api_client, escenario_dos_empresas):
        esc = escenario_dos_empresas
        api_client.force_login(esc["usuario_a"])
        body = api_client.get(EMPRESAS_URL).json()
        ids = [e["id"] for e in body["results"]]
        assert ids == [esc["empresa_a"].id]

    def test_superuser_ve_todas_las_empresas(self, api_client_admin, escenario_dos_empresas):
        esc = escenario_dos_empresas
        body = api_client_admin.get(EMPRESAS_URL).json()
        ids = {e["id"] for e in body["results"]}
        assert {esc["empresa_a"].id, esc["empresa_b"].id} <= ids
