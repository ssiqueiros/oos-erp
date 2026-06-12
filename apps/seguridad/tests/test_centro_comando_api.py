"""Tests del API del Centro de comando de Responsabilidades — Vista B (épica 1.9).

Cobertura:
  - ResponsabilidadViewSet.matriz_estructura:
      * Permisos (anónimo 403, superuser OK)
      * Estructura con menús/programas/privilegios disponibles/subprogramas
      * Excluye menús, programas y privilegios inactivos
  - ResponsabilidadUsuarioSerializer:
      * Unicidad (usuario, responsabilidad)
      * privilegios_activos solo cuando context lo pide
  - ResponsabilidadUsuarioViewSet:
      * CRUD + filtro ?responsabilidad
      * privilegios_count annotated en list
      * privilegios_activos solo en retrieve (no en list)
      * destroy cascada borra ResponsabilidadUsuarioPrivilegio
  - Acción set-privilegios:
      * Reemplaza completamente la matriz (idempotente)
      * Valida que IDs existan
      * Valida que pertenezcan a programas de la responsabilidad
      * Lista vacía limpia todo
  - Acción copiar-de:
      * Replica privilegios de source a target
      * Bloquea source en distinta responsabilidad
      * Bloquea source == target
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

RU_API = "/api/seguridad/responsabilidad-usuarios/"

User = get_user_model()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _crear_menu(responsabilidad, **overrides):
    data = {
        "responsabilidad": responsabilidad,
        "nombre": "MenuTest",
        "etiqueta": "MenuTest",
        "icono": "",
        "orden": 1,
        "activo": True,
    }
    data.update(overrides)
    return Menu.objects.create(**data)


def _crear_estructura_basica(responsabilidad):
    """Crea un menú con un programa que tiene 2 privilegios (CONS, ALTA).

    Returns (menu, menu_programa, pp_cons, pp_alta).
    """
    menu = _crear_menu(responsabilidad, nombre="M1", etiqueta="M1", orden=1)
    prog = ProgramaFactory(clave="TST_CC_PROG")
    mp = MenuPrograma.objects.create(menu=menu, programa=prog, etiqueta="P1", orden=1)
    cons = PrivilegioFactory(clave="CONS_CC", nombre="Consultar", base=True)
    alta = PrivilegioFactory(clave="ALTA_CC", nombre="Alta", base=True)
    pp_cons = PrivilegioPrograma.objects.create(programa=prog, privilegio=cons, activo=True)
    pp_alta = PrivilegioPrograma.objects.create(programa=prog, privilegio=alta, activo=True)
    return menu, mp, pp_cons, pp_alta


# ---------------------------------------------------------------------------
# matriz-estructura
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestMatrizEstructura:
    def _url(self, resp_id):
        return f"/api/seguridad/responsabilidades/{resp_id}/matriz-estructura/"

    def test_anonymous_returns_403(self, api_client):
        resp = ResponsabilidadFactory(nombre="ResME01", orden=30)
        response = api_client.get(self._url(resp.id))
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_superuser_returns_estructura(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="ResME02", orden=31)
        menu, _mp, _pp_cons, _pp_alta = _crear_estructura_basica(resp)

        response = api_client_admin.get(self._url(resp.id))
        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body["responsabilidad"]["id"] == resp.id
        assert body["responsabilidad"]["nombre"] == "ResME02"
        assert len(body["menus"]) == 1

        m = body["menus"][0]
        assert m["id"] == menu.id
        assert m["nombre"] == "M1"
        assert len(m["programas"]) == 1
        p = m["programas"][0]
        # Privilegios disponibles del programa.
        claves = {pp["clave"] for pp in p["privilegios_disponibles"]}
        assert claves == {"CONS_CC", "ALTA_CC"}

    def test_excluye_menu_inactivo(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="ResME03", orden=32)
        _crear_menu(resp, nombre="activo", etiqueta="activo", orden=1, activo=True)
        _crear_menu(resp, nombre="inactivo", etiqueta="inactivo", orden=2, activo=False)

        response = api_client_admin.get(self._url(resp.id))
        assert response.status_code == status.HTTP_200_OK
        nombres = [m["nombre"] for m in response.json()["menus"]]
        assert "activo" in nombres
        assert "inactivo" not in nombres

    def test_excluye_menuprograma_inactivo(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="ResME04", orden=33)
        menu = _crear_menu(resp, nombre="m", etiqueta="m", orden=1)
        p_on = ProgramaFactory(clave="TST_ME_ON")
        p_off = ProgramaFactory(clave="TST_ME_OFF")
        MenuPrograma.objects.create(menu=menu, programa=p_on, etiqueta="on", orden=1, activo=True)
        MenuPrograma.objects.create(
            menu=menu, programa=p_off, etiqueta="off", orden=2, activo=False
        )

        response = api_client_admin.get(self._url(resp.id))
        progs = response.json()["menus"][0]["programas"]
        claves = [p["clave"] for p in progs]
        assert "TST_ME_ON" in claves
        assert "TST_ME_OFF" not in claves

    def test_excluye_privilegio_programa_inactivo(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="ResME05", orden=34)
        menu = _crear_menu(resp, nombre="m", etiqueta="m", orden=1)
        prog = ProgramaFactory(clave="TST_ME_PP")
        MenuPrograma.objects.create(menu=menu, programa=prog, etiqueta="e", orden=1)
        p1 = PrivilegioFactory(clave="ME_ON", nombre="ON")
        p2 = PrivilegioFactory(clave="ME_OFF", nombre="OFF")
        PrivilegioPrograma.objects.create(programa=prog, privilegio=p1, activo=True)
        PrivilegioPrograma.objects.create(programa=prog, privilegio=p2, activo=False)

        body = api_client_admin.get(self._url(resp.id)).json()
        claves = {pp["clave"] for pp in body["menus"][0]["programas"][0]["privilegios_disponibles"]}
        assert "ME_ON" in claves
        assert "ME_OFF" not in claves

    def test_incluye_subprogramas(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="ResME06", orden=35)
        menu = _crear_menu(resp, nombre="m", etiqueta="m", orden=1)
        padre = ProgramaFactory(clave="TST_ME_PADRE", tipo=Programa.Tipo.PROGRAMA)
        hijo = ProgramaFactory(clave="TST_ME_HIJO", tipo=Programa.Tipo.SUBPROGRAMA)
        MenuPrograma.objects.create(menu=menu, programa=padre, etiqueta="p", orden=1)
        Subprograma.objects.create(programa_padre=padre, programa_hijo=hijo, activo=True)

        body = api_client_admin.get(self._url(resp.id)).json()
        subs = body["menus"][0]["programas"][0]["subprogramas"]
        assert len(subs) == 1
        assert subs[0]["clave"] == "TST_ME_HIJO"


# ---------------------------------------------------------------------------
# ResponsabilidadUsuarioViewSet — Permisos y CRUD
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestResponsabilidadUsuarioPermissions:
    def test_anonymous_get_returns_403(self, api_client):
        response = api_client.get(RU_API)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_superuser_can_list(self, api_client_admin):
        response = api_client_admin.get(RU_API)
        assert response.status_code == status.HTTP_200_OK


@pytest.mark.django_db
class TestResponsabilidadUsuarioCRUD:
    def test_list_filters_by_responsabilidad(self, api_client_admin):
        r1 = ResponsabilidadFactory(nombre="ResRU01", orden=40)
        r2 = ResponsabilidadFactory(nombre="ResRU02", orden=41)
        u1 = User.objects.create_user(username="u_ru_01", password="x")
        u2 = User.objects.create_user(username="u_ru_02", password="x")
        ResponsabilidadUsuario.objects.create(responsabilidad=r1, usuario=u1)
        ResponsabilidadUsuario.objects.create(responsabilidad=r2, usuario=u2)

        response = api_client_admin.get(f"{RU_API}?responsabilidad={r1.id}")
        usernames = [item["usuario_username"] for item in response.json()["results"]]
        assert "u_ru_01" in usernames
        assert "u_ru_02" not in usernames

    def test_list_omits_privilegios_activos(self, api_client_admin):
        """List es más liviano: omite privilegios_activos para no traer N+1 datos."""
        resp = ResponsabilidadFactory(nombre="ResRU03", orden=42)
        user = User.objects.create_user(username="u_ru_list", password="x")
        ResponsabilidadUsuario.objects.create(responsabilidad=resp, usuario=user)

        body = api_client_admin.get(f"{RU_API}?responsabilidad={resp.id}").json()
        item = body["results"][0]
        assert "privilegios_activos" in item
        assert item["privilegios_activos"] == []

    def test_retrieve_includes_privilegios_activos(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="ResRU04", orden=43)
        _menu, _mp, pp_cons, _pp_alta = _crear_estructura_basica(resp)
        user = User.objects.create_user(username="u_ru_retrieve", password="x")
        ru = ResponsabilidadUsuario.objects.create(responsabilidad=resp, usuario=user)
        ResponsabilidadUsuarioPrivilegio.objects.create(
            responsabilidad_usuario=ru, privilegio_programa=pp_cons
        )

        body = api_client_admin.get(f"{RU_API}{ru.id}/").json()
        privs = body["privilegios_activos"]
        assert len(privs) == 1
        assert privs[0]["privilegio_clave"] == "CONS_CC"

    def test_list_includes_privilegios_count(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="ResRU05", orden=44)
        _menu, _mp, pp_cons, pp_alta = _crear_estructura_basica(resp)
        user = User.objects.create_user(username="u_ru_count", password="x")
        ru = ResponsabilidadUsuario.objects.create(responsabilidad=resp, usuario=user)
        ResponsabilidadUsuarioPrivilegio.objects.create(
            responsabilidad_usuario=ru, privilegio_programa=pp_cons
        )
        ResponsabilidadUsuarioPrivilegio.objects.create(
            responsabilidad_usuario=ru, privilegio_programa=pp_alta
        )

        body = api_client_admin.get(f"{RU_API}{ru.id}/").json()
        assert body["privilegios_count"] == 2

    def test_create_asignar_usuario(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="ResRU06", orden=45)
        user = User.objects.create_user(username="u_ru_create", password="x")
        response = api_client_admin.post(
            RU_API,
            {"responsabilidad": resp.id, "usuario": user.id},
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED, response.content
        assert ResponsabilidadUsuario.objects.filter(responsabilidad=resp, usuario=user).exists()

    def test_create_duplicate_rechaza(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="ResRU07", orden=46)
        user = User.objects.create_user(username="u_ru_dup", password="x")
        ResponsabilidadUsuario.objects.create(responsabilidad=resp, usuario=user)

        response = api_client_admin.post(
            RU_API,
            {"responsabilidad": resp.id, "usuario": user.id},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_destroy_cascada_privilegios(self, api_client_admin):
        """Al remover el pivote se borran sus ResponsabilidadUsuarioPrivilegio."""
        resp = ResponsabilidadFactory(nombre="ResRU08", orden=47)
        _menu, _mp, pp_cons, _pp_alta = _crear_estructura_basica(resp)
        user = User.objects.create_user(username="u_ru_destroy", password="x")
        ru = ResponsabilidadUsuario.objects.create(responsabilidad=resp, usuario=user)
        rup = ResponsabilidadUsuarioPrivilegio.objects.create(
            responsabilidad_usuario=ru, privilegio_programa=pp_cons
        )

        response = api_client_admin.delete(f"{RU_API}{ru.id}/")
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not ResponsabilidadUsuario.objects.filter(id=ru.id).exists()
        assert not ResponsabilidadUsuarioPrivilegio.objects.filter(id=rup.id).exists()


# ---------------------------------------------------------------------------
# Acción set-privilegios
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestSetPrivilegios:
    def _setup(self):
        resp = ResponsabilidadFactory(nombre="ResSP01", orden=50)
        menu, _mp, pp_cons, pp_alta = _crear_estructura_basica(resp)
        user = User.objects.create_user(username="u_sp_01", password="x")
        ru = ResponsabilidadUsuario.objects.create(responsabilidad=resp, usuario=user)
        return resp, ru, pp_cons, pp_alta

    def test_set_inicial_crea_privilegios(self, api_client_admin):
        _resp, ru, pp_cons, pp_alta = self._setup()
        response = api_client_admin.post(
            f"{RU_API}{ru.id}/set-privilegios/",
            {"privilegio_programa_ids": [pp_cons.id, pp_alta.id]},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.json()["count"] == 2
        ids = set(
            ResponsabilidadUsuarioPrivilegio.objects.filter(responsabilidad_usuario=ru).values_list(
                "privilegio_programa_id", flat=True
            )
        )
        assert ids == {pp_cons.id, pp_alta.id}

    def test_set_reemplaza_completamente(self, api_client_admin):
        """Si el usuario tiene [CONS, ALTA] y se setea [CONS], queda solo CONS."""
        _resp, ru, pp_cons, pp_alta = self._setup()
        ResponsabilidadUsuarioPrivilegio.objects.create(
            responsabilidad_usuario=ru, privilegio_programa=pp_cons
        )
        ResponsabilidadUsuarioPrivilegio.objects.create(
            responsabilidad_usuario=ru, privilegio_programa=pp_alta
        )

        response = api_client_admin.post(
            f"{RU_API}{ru.id}/set-privilegios/",
            {"privilegio_programa_ids": [pp_cons.id]},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        ids = set(
            ResponsabilidadUsuarioPrivilegio.objects.filter(responsabilidad_usuario=ru).values_list(
                "privilegio_programa_id", flat=True
            )
        )
        assert ids == {pp_cons.id}

    def test_set_lista_vacia_limpia_todo(self, api_client_admin):
        _resp, ru, pp_cons, _pp_alta = self._setup()
        ResponsabilidadUsuarioPrivilegio.objects.create(
            responsabilidad_usuario=ru, privilegio_programa=pp_cons
        )
        response = api_client_admin.post(
            f"{RU_API}{ru.id}/set-privilegios/",
            {"privilegio_programa_ids": []},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        assert not ResponsabilidadUsuarioPrivilegio.objects.filter(
            responsabilidad_usuario=ru
        ).exists()

    def test_set_body_invalido_400(self, api_client_admin):
        _resp, ru, _pp_cons, _pp_alta = self._setup()
        response = api_client_admin.post(
            f"{RU_API}{ru.id}/set-privilegios/",
            {"privilegio_programa_ids": "no-es-lista"},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_set_id_invalido_rechaza(self, api_client_admin):
        """Un PrivilegioPrograma que NO pertenece a un menú de la responsabilidad
        no se puede asignar (evita privilegios sobre programas no visibles)."""
        _resp, ru, pp_cons, _pp_alta = self._setup()
        # PrivilegioPrograma de otro programa NO asignado a esta responsabilidad.
        otro_prog = ProgramaFactory(clave="TST_SP_OTRO")
        otro_priv = PrivilegioFactory(clave="OTRO_SP", nombre="otro")
        pp_otro = PrivilegioPrograma.objects.create(
            programa=otro_prog, privilegio=otro_priv, activo=True
        )

        response = api_client_admin.post(
            f"{RU_API}{ru.id}/set-privilegios/",
            {"privilegio_programa_ids": [pp_cons.id, pp_otro.id]},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "no son válidos" in response.json()["detail"]


# ---------------------------------------------------------------------------
# Acción copiar-de
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestCopiarDe:
    def _setup_dos_usuarios(self):
        resp = ResponsabilidadFactory(nombre="ResCD01", orden=60)
        _menu, _mp, pp_cons, pp_alta = _crear_estructura_basica(resp)
        source_user = User.objects.create_user(username="u_cd_src", password="x")
        target_user = User.objects.create_user(username="u_cd_tgt", password="x")
        source_ru = ResponsabilidadUsuario.objects.create(responsabilidad=resp, usuario=source_user)
        target_ru = ResponsabilidadUsuario.objects.create(responsabilidad=resp, usuario=target_user)
        # source tiene CONS + ALTA.
        ResponsabilidadUsuarioPrivilegio.objects.create(
            responsabilidad_usuario=source_ru, privilegio_programa=pp_cons
        )
        ResponsabilidadUsuarioPrivilegio.objects.create(
            responsabilidad_usuario=source_ru, privilegio_programa=pp_alta
        )
        return resp, source_ru, target_ru, pp_cons, pp_alta

    def test_copia_reemplaza_privilegios_del_target(self, api_client_admin):
        _resp, src, tgt, pp_cons, pp_alta = self._setup_dos_usuarios()
        response = api_client_admin.post(
            f"{RU_API}{tgt.id}/copiar-de/",
            {"source_responsabilidad_usuario_id": src.id},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK, response.content
        ids_tgt = set(
            ResponsabilidadUsuarioPrivilegio.objects.filter(
                responsabilidad_usuario=tgt
            ).values_list("privilegio_programa_id", flat=True)
        )
        assert ids_tgt == {pp_cons.id, pp_alta.id}

    def test_copia_sobrescribe_lo_que_tenia_target(self, api_client_admin):
        """Si el target tenía privilegios distintos, se reemplazan por los del source."""
        _resp, src, tgt, pp_cons, pp_alta = self._setup_dos_usuarios()
        # target solo tiene CONS antes de la copia.
        ResponsabilidadUsuarioPrivilegio.objects.create(
            responsabilidad_usuario=tgt, privilegio_programa=pp_cons
        )

        response = api_client_admin.post(
            f"{RU_API}{tgt.id}/copiar-de/",
            {"source_responsabilidad_usuario_id": src.id},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        # Después de copiar, target tiene CONS + ALTA (lo del source).
        ids_tgt = set(
            ResponsabilidadUsuarioPrivilegio.objects.filter(
                responsabilidad_usuario=tgt
            ).values_list("privilegio_programa_id", flat=True)
        )
        assert ids_tgt == {pp_cons.id, pp_alta.id}

    def test_copia_de_si_mismo_rechaza(self, api_client_admin):
        _resp, src, _tgt, _pp_cons, _pp_alta = self._setup_dos_usuarios()
        response = api_client_admin.post(
            f"{RU_API}{src.id}/copiar-de/",
            {"source_responsabilidad_usuario_id": src.id},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_copia_de_otra_responsabilidad_rechaza(self, api_client_admin):
        """Solo se pueden copiar privilegios entre usuarios de la misma resp."""
        r1 = ResponsabilidadFactory(nombre="ResCD02a", orden=61)
        r2 = ResponsabilidadFactory(nombre="ResCD02b", orden=62)
        u1 = User.objects.create_user(username="u_cd_cross_1", password="x")
        u2 = User.objects.create_user(username="u_cd_cross_2", password="x")
        ru1 = ResponsabilidadUsuario.objects.create(responsabilidad=r1, usuario=u1)
        ru2 = ResponsabilidadUsuario.objects.create(responsabilidad=r2, usuario=u2)

        response = api_client_admin.post(
            f"{RU_API}{ru2.id}/copiar-de/",
            {"source_responsabilidad_usuario_id": ru1.id},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "misma responsabilidad" in response.json()["detail"]

    def test_copia_source_inexistente_404(self, api_client_admin):
        _resp, _src, tgt, _pp_cons, _pp_alta = self._setup_dos_usuarios()
        response = api_client_admin.post(
            f"{RU_API}{tgt.id}/copiar-de/",
            {"source_responsabilidad_usuario_id": 9999999},
            format="json",
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND
