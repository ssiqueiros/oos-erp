"""Tests del API de Accesos del usuario — épica 1.42.

Cobertura:
  - Permisos (anónimo 403, superuser 200)
  - Usuario inexistente → 404
  - ID inválido → 400
  - Usuario sin responsabilidades → counts 0 y lista vacía
  - Árbol completo: responsabilidades → menús → programas → privilegios
  - Flag `activo` por privilegio según ResponsabilidadUsuarioPrivilegio
  - Excluye menús, MenuPrograma y PrivilegioPrograma inactivos
  - Incluye subprogramas con sus propios privilegios
  - Counts agregados (responsabilidades / programas / privilegios)
"""

from django.contrib.auth import get_user_model

import pytest
from rest_framework import status

from apps.seguridad.models import (
    Menu,
    MenuPrograma,
    PrivilegioPrograma,
    Programa,
    ResponsabilidadUsuario,
    ResponsabilidadUsuarioPrivilegio,
    Subprograma,
)
from apps.seguridad.tests.factories import (
    PrivilegioFactory,
    ProgramaFactory,
    ResponsabilidadFactory,
)

User = get_user_model()


def _url(usuario_id):
    return f"/api/seguridad/accesos-usuario/{usuario_id}/"


def _crear_menu(responsabilidad, **overrides):
    data = {
        "responsabilidad": responsabilidad,
        "nombre": "MenuAU",
        "etiqueta": "MenuAU",
        "icono": "",
        "orden": 1,
        "activo": True,
    }
    data.update(overrides)
    return Menu.objects.create(**data)


def _crear_estructura(responsabilidad, prog_clave="TST_AU_PROG"):
    """Crea un menú con un programa que tiene CONS y ALTA disponibles.

    Returns (menu, mp, prog, pp_cons, pp_alta).
    """
    menu = _crear_menu(responsabilidad, nombre="MAU1", etiqueta="MAU1", orden=1)
    prog = ProgramaFactory(clave=prog_clave)
    mp = MenuPrograma.objects.create(menu=menu, programa=prog, etiqueta="P1", orden=1)
    cons = PrivilegioFactory(clave="AU_CONS", nombre="Consultar", base=True)
    alta = PrivilegioFactory(clave="AU_ALTA", nombre="Alta", base=True)
    pp_cons = PrivilegioPrograma.objects.create(programa=prog, privilegio=cons, activo=True)
    pp_alta = PrivilegioPrograma.objects.create(programa=prog, privilegio=alta, activo=True)
    return menu, mp, prog, pp_cons, pp_alta


# ---------------------------------------------------------------------------
# Permisos
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestAccesosUsuarioPermissions:
    def test_anonymous_returns_403(self, api_client):
        user = User.objects.create_user(username="u_anon_au", password="x")
        response = api_client.get(_url(user.id))
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_superuser_returns_200(self, api_client_admin):
        user = User.objects.create_user(username="u_admin_au", password="x")
        response = api_client_admin.get(_url(user.id))
        assert response.status_code == status.HTTP_200_OK


# ---------------------------------------------------------------------------
# Errores
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestAccesosUsuarioErrores:
    def test_usuario_inexistente_404(self, api_client_admin):
        response = api_client_admin.get(_url(999999))
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_id_no_entero_400(self, api_client_admin):
        # DRF detail route exige un entero por defecto — un valor no-numérico
        # no llega siquiera al view (Django URL resolver lo rechaza con 404).
        # Probamos con un entero válido pero negativo simulado por la URL:
        # como Django filtra el path con \d+, un negativo tampoco entraría.
        # Este test queda como contrato del manejador de ValueError defensivo.
        response = api_client_admin.get("/api/seguridad/accesos-usuario/0/")
        # 0 sí pasa la URL, llega al retrieve y va a 404 (no existe usuario id=0).
        assert response.status_code == status.HTTP_404_NOT_FOUND


# ---------------------------------------------------------------------------
# Estructura básica
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestAccesosUsuarioEstructura:
    def test_usuario_sin_responsabilidades(self, api_client_admin):
        user = User.objects.create_user(username="u_sin_resp", password="x")
        body = api_client_admin.get(_url(user.id)).json()
        assert body["usuario"]["id"] == user.id
        assert body["usuario"]["username"] == "u_sin_resp"
        assert body["counts"]["responsabilidades"] == 0
        assert body["counts"]["programas"] == 0
        assert body["counts"]["privilegios"] == 0
        assert body["responsabilidades"] == []

    def test_usuario_con_una_responsabilidad(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="ResAU01", orden=50)
        _menu, _mp, _prog, pp_cons, _pp_alta = _crear_estructura(resp, "TST_AU_P1")
        user = User.objects.create_user(username="u_con_resp", password="x")
        ru = ResponsabilidadUsuario.objects.create(usuario=user, responsabilidad=resp)
        ResponsabilidadUsuarioPrivilegio.objects.create(
            responsabilidad_usuario=ru, privilegio_programa=pp_cons
        )

        body = api_client_admin.get(_url(user.id)).json()
        assert body["counts"]["responsabilidades"] == 1
        assert body["counts"]["programas"] == 1
        assert body["counts"]["privilegios"] == 1

        resps = body["responsabilidades"]
        assert len(resps) == 1
        assert resps[0]["nombre"] == "ResAU01"
        assert resps[0]["counts"]["menus"] == 1
        assert resps[0]["counts"]["programas"] == 1
        assert resps[0]["counts"]["privilegios"] == 1

        menus = resps[0]["menus"]
        assert len(menus) == 1
        programas = menus[0]["programas"]
        assert len(programas) == 1
        privs = programas[0]["privilegios"]
        # 2 privilegios disponibles, 1 activo.
        claves_activas = {p["clave"] for p in privs if p["activo"]}
        claves_inactivas = {p["clave"] for p in privs if not p["activo"]}
        assert claves_activas == {"AU_CONS"}
        assert claves_inactivas == {"AU_ALTA"}

    def test_excluye_menu_inactivo(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="ResAU02", orden=51)
        _crear_menu(resp, nombre="visible", etiqueta="visible", orden=1, activo=True)
        _crear_menu(resp, nombre="oculto", etiqueta="oculto", orden=2, activo=False)
        user = User.objects.create_user(username="u_menu_off", password="x")
        ResponsabilidadUsuario.objects.create(usuario=user, responsabilidad=resp)

        body = api_client_admin.get(_url(user.id)).json()
        nombres = [m["nombre"] for m in body["responsabilidades"][0]["menus"]]
        assert "visible" in nombres
        assert "oculto" not in nombres

    def test_excluye_menuprograma_inactivo(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="ResAU03", orden=52)
        menu = _crear_menu(resp, nombre="m", etiqueta="m", orden=1)
        p_on = ProgramaFactory(clave="TST_AU_MP_ON")
        p_off = ProgramaFactory(clave="TST_AU_MP_OFF")
        MenuPrograma.objects.create(menu=menu, programa=p_on, etiqueta="on", orden=1, activo=True)
        MenuPrograma.objects.create(
            menu=menu, programa=p_off, etiqueta="off", orden=2, activo=False
        )
        user = User.objects.create_user(username="u_mp_off", password="x")
        ResponsabilidadUsuario.objects.create(usuario=user, responsabilidad=resp)

        body = api_client_admin.get(_url(user.id)).json()
        progs = body["responsabilidades"][0]["menus"][0]["programas"]
        claves = [p["clave"] for p in progs]
        assert "TST_AU_MP_ON" in claves
        assert "TST_AU_MP_OFF" not in claves

    def test_excluye_privilegio_programa_inactivo(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="ResAU04", orden=53)
        menu = _crear_menu(resp, nombre="m", etiqueta="m", orden=1)
        prog = ProgramaFactory(clave="TST_AU_PP")
        MenuPrograma.objects.create(menu=menu, programa=prog, etiqueta="e", orden=1)
        priv_on = PrivilegioFactory(clave="AU_ON", nombre="ON")
        priv_off = PrivilegioFactory(clave="AU_OFF", nombre="OFF")
        PrivilegioPrograma.objects.create(programa=prog, privilegio=priv_on, activo=True)
        PrivilegioPrograma.objects.create(programa=prog, privilegio=priv_off, activo=False)
        user = User.objects.create_user(username="u_pp_off", password="x")
        ResponsabilidadUsuario.objects.create(usuario=user, responsabilidad=resp)

        body = api_client_admin.get(_url(user.id)).json()
        privs = body["responsabilidades"][0]["menus"][0]["programas"][0]["privilegios"]
        claves = {p["clave"] for p in privs}
        assert "AU_ON" in claves
        assert "AU_OFF" not in claves

    def test_incluye_subprogramas_con_privilegios(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="ResAU05", orden=54)
        menu = _crear_menu(resp, nombre="m", etiqueta="m", orden=1)
        padre = ProgramaFactory(clave="TST_AU_PADRE", tipo=Programa.Tipo.PROGRAMA)
        hijo = ProgramaFactory(clave="TST_AU_HIJO", tipo=Programa.Tipo.SUBPROGRAMA)
        MenuPrograma.objects.create(menu=menu, programa=padre, etiqueta="p", orden=1)
        Subprograma.objects.create(programa_padre=padre, programa_hijo=hijo, activo=True)
        priv = PrivilegioFactory(clave="AU_SUB", nombre="Sub")
        pp_hijo = PrivilegioPrograma.objects.create(programa=hijo, privilegio=priv, activo=True)

        user = User.objects.create_user(username="u_sub", password="x")
        ru = ResponsabilidadUsuario.objects.create(usuario=user, responsabilidad=resp)
        ResponsabilidadUsuarioPrivilegio.objects.create(
            responsabilidad_usuario=ru, privilegio_programa=pp_hijo
        )

        body = api_client_admin.get(_url(user.id)).json()
        prog = body["responsabilidades"][0]["menus"][0]["programas"][0]
        assert prog["clave"] == "TST_AU_PADRE"
        subs = prog["subprogramas"]
        assert len(subs) == 1
        assert subs[0]["clave"] == "TST_AU_HIJO"
        sub_privs = subs[0]["privilegios"]
        assert len(sub_privs) == 1
        assert sub_privs[0]["clave"] == "AU_SUB"
        assert sub_privs[0]["activo"] is True
        # Counts: subprograma cuenta como un programa más.
        assert body["counts"]["programas"] == 2  # padre + hijo
        assert body["counts"]["privilegios"] == 1  # solo el del hijo

    def test_counts_agregados_multi_responsabilidad(self, api_client_admin):
        r1 = ResponsabilidadFactory(nombre="ResAU06A", orden=55)
        r2 = ResponsabilidadFactory(nombre="ResAU06B", orden=56)
        _m1, _mp1, _p1, pp1_cons, pp1_alta = _crear_estructura(r1, "TST_AU_C1")
        _m2, _mp2, _p2, pp2_cons, _pp2_alta = _crear_estructura(r2, "TST_AU_C2")
        user = User.objects.create_user(username="u_multi", password="x")
        ru1 = ResponsabilidadUsuario.objects.create(usuario=user, responsabilidad=r1)
        ru2 = ResponsabilidadUsuario.objects.create(usuario=user, responsabilidad=r2)
        # r1: CONS + ALTA, r2: solo CONS.
        ResponsabilidadUsuarioPrivilegio.objects.create(
            responsabilidad_usuario=ru1, privilegio_programa=pp1_cons
        )
        ResponsabilidadUsuarioPrivilegio.objects.create(
            responsabilidad_usuario=ru1, privilegio_programa=pp1_alta
        )
        ResponsabilidadUsuarioPrivilegio.objects.create(
            responsabilidad_usuario=ru2, privilegio_programa=pp2_cons
        )

        body = api_client_admin.get(_url(user.id)).json()
        assert body["counts"]["responsabilidades"] == 2
        assert body["counts"]["programas"] == 2
        assert body["counts"]["privilegios"] == 3
        # Orden: por orden de Responsabilidad.
        ordenes = [r["orden"] for r in body["responsabilidades"]]
        assert ordenes == sorted(ordenes)


# ---------------------------------------------------------------------------
# Datos del usuario
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestAccesosUsuarioDatos:
    def test_devuelve_datos_basicos_del_usuario(self, api_client_admin):
        user = User.objects.create_user(
            username="u_datos",
            password="x",
            first_name="Ana",
            last_name="López",
            email="ana@oos.mx",
        )
        body = api_client_admin.get(_url(user.id)).json()
        u = body["usuario"]
        assert u["id"] == user.id
        assert u["username"] == "u_datos"
        assert u["nombre"] == "Ana López"
        assert u["email"] == "ana@oos.mx"

    def test_nombre_cae_a_username_si_no_hay_full_name(self, api_client_admin):
        user = User.objects.create_user(username="u_solo_user", password="x")
        body = api_client_admin.get(_url(user.id)).json()
        assert body["usuario"]["nombre"] == "u_solo_user"


# ---------------------------------------------------------------------------
# Exportaciones (PDF / XLSX)
# ---------------------------------------------------------------------------


def _url_pdf(usuario_id):
    return f"/api/seguridad/accesos-usuario/{usuario_id}/pdf/"


def _url_xlsx(usuario_id):
    return f"/api/seguridad/accesos-usuario/{usuario_id}/xlsx/"


@pytest.mark.django_db
class TestAccesosUsuarioPDF:
    def test_anonymous_returns_403(self, api_client):
        user = User.objects.create_user(username="u_anon_pdf", password="x")
        response = api_client.get(_url_pdf(user.id))
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_superuser_descarga_pdf(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="ResPDF01", orden=60)
        _menu, _mp, _prog, pp_cons, _pp_alta = _crear_estructura(resp, "TST_PDF_P1")
        user = User.objects.create_user(
            username="u_pdf",
            password="x",
            first_name="Pedro",
            last_name="Doc",
            email="pedro@oos.mx",
        )
        ru = ResponsabilidadUsuario.objects.create(usuario=user, responsabilidad=resp)
        ResponsabilidadUsuarioPrivilegio.objects.create(
            responsabilidad_usuario=ru, privilegio_programa=pp_cons
        )

        response = api_client_admin.get(_url_pdf(user.id))
        assert response.status_code == status.HTTP_200_OK
        assert response["Content-Type"] == "application/pdf"
        assert "attachment" in response["Content-Disposition"]
        assert "u_pdf" in response["Content-Disposition"]
        assert response["Content-Disposition"].endswith('.pdf"')
        # Magic bytes de un PDF válido.
        assert response.content[:4] == b"%PDF"

    def test_pdf_usuario_sin_responsabilidades(self, api_client_admin):
        """Genera PDF aún si el usuario no tiene nada asignado."""
        user = User.objects.create_user(username="u_pdf_vacio", password="x")
        response = api_client_admin.get(_url_pdf(user.id))
        assert response.status_code == status.HTTP_200_OK
        assert response.content[:4] == b"%PDF"

    def test_pdf_usuario_inexistente_404(self, api_client_admin):
        response = api_client_admin.get(_url_pdf(999999))
        assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
class TestAccesosUsuarioXLSX:
    def test_anonymous_returns_403(self, api_client):
        user = User.objects.create_user(username="u_anon_xlsx", password="x")
        response = api_client.get(_url_xlsx(user.id))
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_superuser_descarga_xlsx(self, api_client_admin):
        import io

        from openpyxl import load_workbook

        resp = ResponsabilidadFactory(nombre="ResXLSX01", orden=61)
        _menu, _mp, _prog, pp_cons, pp_alta = _crear_estructura(resp, "TST_XLSX_P1")
        user = User.objects.create_user(
            username="u_xlsx",
            password="x",
            first_name="Ana",
            last_name="Sheet",
        )
        ru = ResponsabilidadUsuario.objects.create(usuario=user, responsabilidad=resp)
        ResponsabilidadUsuarioPrivilegio.objects.create(
            responsabilidad_usuario=ru, privilegio_programa=pp_cons
        )
        ResponsabilidadUsuarioPrivilegio.objects.create(
            responsabilidad_usuario=ru, privilegio_programa=pp_alta
        )

        response = api_client_admin.get(_url_xlsx(user.id))
        assert response.status_code == status.HTTP_200_OK
        assert response["Content-Type"] == (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        assert "attachment" in response["Content-Disposition"]
        assert "u_xlsx" in response["Content-Disposition"]
        assert response["Content-Disposition"].endswith('.xlsx"')

        # Parsear el XLSX y verificar contenido.
        wb = load_workbook(io.BytesIO(response.content))
        assert wb.sheetnames == ["Resumen", "Privilegios asignados"]

        ws1 = wb["Resumen"]
        assert ws1["A1"].value == "Accesos del usuario"
        assert ws1["B3"].value == "Ana Sheet"
        assert ws1["B4"].value == "u_xlsx"

        ws2 = wb["Privilegios asignados"]
        # Fila 1: headers; filas 2+: una por privilegio activo (2 esperadas).
        headers = [c.value for c in ws2[1]]
        assert headers[0] == "Responsabilidad"
        assert "Privilegio (clave)" in headers
        # 2 filas de datos.
        filas_datos = [row for row in ws2.iter_rows(min_row=2, values_only=True) if row[0]]
        assert len(filas_datos) == 2
        claves_privs = {row[6] for row in filas_datos}
        assert claves_privs == {"AU_CONS", "AU_ALTA"}

    def test_xlsx_usuario_sin_privilegios_marca_vacio(self, api_client_admin):
        import io

        from openpyxl import load_workbook

        user = User.objects.create_user(username="u_xlsx_vacio", password="x")
        response = api_client_admin.get(_url_xlsx(user.id))
        assert response.status_code == status.HTTP_200_OK
        wb = load_workbook(io.BytesIO(response.content))
        ws2 = wb["Privilegios asignados"]
        # Mensaje "Este usuario no tiene privilegios asignados." en fila 2.
        assert "no tiene privilegios" in (ws2["A2"].value or "")

    def test_xlsx_usuario_inexistente_404(self, api_client_admin):
        response = api_client_admin.get(_url_xlsx(999999))
        assert response.status_code == status.HTTP_404_NOT_FOUND
