"""Tests del context processor `menu_dinamico` — épica 1.4.

Cobertura:
  - Anónimo / superuser / usuario con asignaciones / usuario sin asignaciones.
  - Filtrado por privilegio CONS para usuarios normales.
  - Filtrado por `activo=False` en Responsabilidad, Menu y Programa.
  - Filtrado por `tipo != PROGRAMA`.
  - Filtrado por `url_name` que no resuelve con `reverse()`.
  - Ordenamiento por `orden` en cada nivel.
"""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory

import pytest

from apps.seguridad.context_processors import menu_dinamico
from apps.seguridad.models import (
    Menu,
    MenuPrograma,
    PrivilegioPrograma,
    Programa,
    ResponsabilidadUsuario,
    ResponsabilidadUsuarioPrivilegio,
)
from apps.seguridad.tests.factories import ProgramaFactory, ResponsabilidadFactory

User = get_user_model()


def _request(user, path="/"):
    rf = RequestFactory()
    req = rf.get(path)
    req.user = user
    return req


def _menu(responsabilidad, **overrides):
    data = {
        "responsabilidad": responsabilidad,
        "nombre": "Catálogos",
        "etiqueta": "Catálogos",
        "icono": "",
        "orden": 1,
        "activo": True,
    }
    data.update(overrides)
    return Menu.objects.create(**data)


def _asignar(menu, programa, **overrides):
    data = {"menu": menu, "programa": programa, "etiqueta": "Item", "orden": 1, "activo": True}
    data.update(overrides)
    return MenuPrograma.objects.create(**data)


def _dar_cons(usuario, responsabilidad, programa, privilegio_cons):
    """Asigna a `usuario` el privilegio CONS sobre `programa` dentro de `responsabilidad`."""
    pp = PrivilegioPrograma.objects.create(
        programa=programa, privilegio=privilegio_cons, activo=True
    )
    ru, _ = ResponsabilidadUsuario.objects.get_or_create(
        usuario=usuario, responsabilidad=responsabilidad
    )
    ResponsabilidadUsuarioPrivilegio.objects.create(
        responsabilidad_usuario=ru, privilegio_programa=pp
    )
    return pp, ru


@pytest.fixture
def usuario(db):
    return User.objects.create_user(
        username="empleado_test",
        email="empleado_test@oos.mx",
        password="Test1234!Strong",
        estado="active",
    )


# ---------------------------------------------------------------------------
# Casos
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestMenuDinamico:
    def test_anonimo_retorna_vacio(self):
        ctx = menu_dinamico(_request(AnonymousUser()))
        assert ctx == {"menu_dinamico": []}

    def test_request_sin_user_retorna_vacio(self):
        rf = RequestFactory()
        req = rf.get("/")
        # No asignar req.user — algunos middlewares pueden no haber corrido aún
        ctx = menu_dinamico(req)
        assert ctx == {"menu_dinamico": []}

    def test_superuser_ve_todas_las_responsabilidades_activas(self, superuser):
        resp = ResponsabilidadFactory(nombre="ModSuper", orden=50, icono="shield")
        menu = _menu(resp, etiqueta="Catálogos", orden=1)
        prog = ProgramaFactory(clave="TST_ADMIN_INDEX", url_name="admin:index")
        _asignar(menu, prog, etiqueta="Admin", orden=1)

        ctx = menu_dinamico(_request(superuser))

        modulos = [r["nombre"] for r in ctx["menu_dinamico"]]
        assert "ModSuper" in modulos
        nodo = next(r for r in ctx["menu_dinamico"] if r["nombre"] == "ModSuper")
        assert nodo["icono"] == "shield"
        assert nodo["orden"] == 50
        assert len(nodo["menus"]) == 1
        assert nodo["menus"][0]["etiqueta"] == "Catálogos"
        assert nodo["menus"][0]["programas"][0]["etiqueta"] == "Admin"
        assert nodo["menus"][0]["programas"][0]["view_name"] == "admin:index"

    def test_superuser_no_ve_responsabilidad_inactiva(self, superuser):
        ResponsabilidadFactory(nombre="ModInactivo", orden=51, activo=False)

        ctx = menu_dinamico(_request(superuser))

        nombres = [r["nombre"] for r in ctx["menu_dinamico"]]
        assert "ModInactivo" not in nombres

    def test_usuario_sin_asignaciones_no_ve_nada(self, usuario):
        ResponsabilidadFactory(nombre="ModX", orden=60)

        ctx = menu_dinamico(_request(usuario))

        assert ctx == {"menu_dinamico": []}

    def test_usuario_con_cons_ve_su_modulo(self, usuario, privilegios_base):
        resp = ResponsabilidadFactory(nombre="ModConCons", orden=61)
        menu = _menu(resp, etiqueta="Catálogos", orden=1)
        prog = ProgramaFactory(clave="TST_CONS", url_name="admin:index")
        _asignar(menu, prog, etiqueta="Mi pantalla", orden=1)
        _dar_cons(usuario, resp, prog, privilegios_base["CONS"])

        ctx = menu_dinamico(_request(usuario))

        nombres = [r["nombre"] for r in ctx["menu_dinamico"]]
        assert nombres == ["ModConCons"]
        nodo = ctx["menu_dinamico"][0]
        assert nodo["menus"][0]["programas"][0]["etiqueta"] == "Mi pantalla"

    def test_usuario_sin_cons_no_ve_programa(self, usuario, privilegios_base):
        """Si tiene la Responsabilidad pero solo ALTA (no CONS), no aparece."""
        resp = ResponsabilidadFactory(nombre="ModSinCons", orden=62)
        menu = _menu(resp, etiqueta="X", orden=1)
        prog = ProgramaFactory(clave="TST_NO_CONS", url_name="admin:index")
        _asignar(menu, prog, etiqueta="Pantalla", orden=1)
        # Solo ALTA, sin CONS
        pp_alta = PrivilegioPrograma.objects.create(
            programa=prog, privilegio=privilegios_base["ALTA"], activo=True
        )
        ru = ResponsabilidadUsuario.objects.create(usuario=usuario, responsabilidad=resp)
        ResponsabilidadUsuarioPrivilegio.objects.create(
            responsabilidad_usuario=ru, privilegio_programa=pp_alta
        )

        ctx = menu_dinamico(_request(usuario))

        assert ctx == {"menu_dinamico": []}

    def test_url_name_no_resoluble_se_omite(self, superuser):
        resp = ResponsabilidadFactory(nombre="ModUrlRota", orden=63)
        menu = _menu(resp, etiqueta="X", orden=1)
        prog_ok = ProgramaFactory(clave="TST_OK", url_name="admin:index")
        prog_rota = ProgramaFactory(clave="TST_ROTA", url_name="ruta:inexistente")
        _asignar(menu, prog_ok, etiqueta="OK", orden=1)
        _asignar(menu, prog_rota, etiqueta="Rota", orden=2)

        ctx = menu_dinamico(_request(superuser))

        nodo = next(r for r in ctx["menu_dinamico"] if r["nombre"] == "ModUrlRota")
        etiquetas = [p["etiqueta"] for p in nodo["menus"][0]["programas"]]
        assert etiquetas == ["OK"]

    def test_programa_subprograma_no_aparece(self, superuser):
        resp = ResponsabilidadFactory(nombre="ModSubprog", orden=64)
        menu = _menu(resp, etiqueta="X", orden=1)
        prog_main = ProgramaFactory(
            clave="TST_MAIN", url_name="admin:index", tipo=Programa.Tipo.PROGRAMA
        )
        prog_sub = ProgramaFactory(
            clave="TST_SUB", url_name="admin:index", tipo=Programa.Tipo.SUBPROGRAMA
        )
        _asignar(menu, prog_main, etiqueta="Principal", orden=1)
        _asignar(menu, prog_sub, etiqueta="Sub", orden=2)

        ctx = menu_dinamico(_request(superuser))

        nodo = next(r for r in ctx["menu_dinamico"] if r["nombre"] == "ModSubprog")
        etiquetas = [p["etiqueta"] for p in nodo["menus"][0]["programas"]]
        assert etiquetas == ["Principal"]

    def test_programa_inactivo_no_aparece(self, superuser):
        resp = ResponsabilidadFactory(nombre="ModProgInact", orden=65)
        menu = _menu(resp, etiqueta="X", orden=1)
        prog_activo = ProgramaFactory(clave="TST_ACT", url_name="admin:index", activo=True)
        prog_inactivo = ProgramaFactory(clave="TST_INACT", url_name="admin:index", activo=False)
        _asignar(menu, prog_activo, etiqueta="Activo", orden=1)
        _asignar(menu, prog_inactivo, etiqueta="Inactivo", orden=2)

        ctx = menu_dinamico(_request(superuser))

        nodo = next(r for r in ctx["menu_dinamico"] if r["nombre"] == "ModProgInact")
        etiquetas = [p["etiqueta"] for p in nodo["menus"][0]["programas"]]
        assert etiquetas == ["Activo"]

    def test_menu_inactivo_no_aparece(self, superuser):
        resp = ResponsabilidadFactory(nombre="ModMenuInact", orden=66)
        menu_inact = _menu(resp, etiqueta="MenuInact", orden=1, activo=False)
        prog = ProgramaFactory(clave="TST_MI", url_name="admin:index")
        _asignar(menu_inact, prog, etiqueta="P", orden=1)

        ctx = menu_dinamico(_request(superuser))

        nodos = [r for r in ctx["menu_dinamico"] if r["nombre"] == "ModMenuInact"]
        # Responsabilidad existe pero sus menús están inactivos -> queda fuera del árbol
        assert nodos == []

    def test_is_active_marca_la_url_exacta(self, superuser):
        from django.urls import reverse

        resp = ResponsabilidadFactory(nombre="ModActExacta", orden=80)
        menu = _menu(resp, etiqueta="X", orden=1)
        prog = ProgramaFactory(clave="TST_ACT_EXACT", url_name="admin:index")
        _asignar(menu, prog, etiqueta="Admin", orden=1)
        admin_path = reverse("admin:index")

        ctx = menu_dinamico(_request(superuser, path=admin_path))

        nodo = next(r for r in ctx["menu_dinamico"] if r["nombre"] == "ModActExacta")
        assert nodo["menus"][0]["programas"][0]["is_active"] is True

    def test_is_active_marca_sub_rutas(self, superuser):
        from django.urls import reverse

        resp = ResponsabilidadFactory(nombre="ModActSub", orden=81)
        menu = _menu(resp, etiqueta="X", orden=1)
        prog = ProgramaFactory(clave="TST_ACT_SUB", url_name="admin:index")
        _asignar(menu, prog, etiqueta="Admin", orden=1)
        base = reverse("admin:index")
        sub_path = base + "auth/user/"

        ctx = menu_dinamico(_request(superuser, path=sub_path))

        nodo = next(r for r in ctx["menu_dinamico"] if r["nombre"] == "ModActSub")
        assert nodo["menus"][0]["programas"][0]["is_active"] is True

    def test_is_active_no_marca_rutas_distintas(self, superuser):
        resp = ResponsabilidadFactory(nombre="ModNoAct", orden=82)
        menu = _menu(resp, etiqueta="X", orden=1)
        prog = ProgramaFactory(clave="TST_NO_ACT", url_name="admin:index")
        _asignar(menu, prog, etiqueta="Admin", orden=1)

        ctx = menu_dinamico(_request(superuser, path="/otro/path/totalmente/distinto/"))

        nodo = next(r for r in ctx["menu_dinamico"] if r["nombre"] == "ModNoAct")
        assert nodo["menus"][0]["programas"][0]["is_active"] is False

    def test_orden_se_respeta_en_cada_nivel(self, superuser, privilegios_base):
        # Responsabilidades con orden distinto
        r2 = ResponsabilidadFactory(nombre="Segundo", orden=72)
        r1 = ResponsabilidadFactory(nombre="Primero", orden=71)
        # En cada responsabilidad, varios menús
        m1_b = _menu(r1, etiqueta="B", orden=2)
        m1_a = _menu(r1, etiqueta="A", orden=1)
        m2_a = _menu(r2, etiqueta="UnicoR2", orden=1)
        # En cada menú, varios programas
        prog_x = ProgramaFactory(clave="TST_ORDX", url_name="admin:index")
        prog_y = ProgramaFactory(clave="TST_ORDY", url_name="admin:index")
        prog_z = ProgramaFactory(clave="TST_ORDZ", url_name="admin:index")
        _asignar(m1_a, prog_x, etiqueta="X", orden=2)
        _asignar(m1_a, prog_y, etiqueta="Y", orden=1)
        _asignar(m1_b, prog_z, etiqueta="Z", orden=1)
        _asignar(m2_a, prog_x, etiqueta="X-R2", orden=1)

        ctx = menu_dinamico(_request(superuser))

        nombres = [r["nombre"] for r in ctx["menu_dinamico"]]
        # Primero (71) antes que Segundo (72), pero pueden venir otras responsabilidades
        # de fixtures globales con orden distinto. Solo verificamos orden relativo.
        assert nombres.index("Primero") < nombres.index("Segundo")
        nodo_primero = next(r for r in ctx["menu_dinamico"] if r["nombre"] == "Primero")
        assert [m["etiqueta"] for m in nodo_primero["menus"]] == ["A", "B"]
        # En el menú A: Y (orden 1) antes que X (orden 2)
        assert [p["etiqueta"] for p in nodo_primero["menus"][0]["programas"]] == ["Y", "X"]
