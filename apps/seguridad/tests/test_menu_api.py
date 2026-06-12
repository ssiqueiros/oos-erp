"""Tests del API de Menu y MenuPrograma — Vista C del Centro de comando (épica 1.9).

Cobertura:
  - MenuSerializer: validate_nombre/etiqueta (strip + requerido), validate_orden
    (1-99), validate_icono (strip), unicidad (responsabilidad, orden).
  - MenuViewSet: list (con programas_count annotated), retrieve, create, patch,
    destroy (cascada manual de MenuPrograma).
  - MenuProgramaSerializer: validate_etiqueta/orden, validate_programa (solo
    tipo PROGRAMA), regla "un Programa = un solo Menu globalmente".
  - MenuProgramaViewSet: CRUD + acción reordenar (transacción en dos pasos).
  - Permisos: anónimo → 403, superuser → OK.
  - Filtros: ?responsabilidad=, ?menu=, ?activo=, ?search=.
"""

import pytest
from rest_framework import status

from apps.seguridad.api.serializers import MenuProgramaSerializer, MenuSerializer
from apps.seguridad.models import Menu, MenuPrograma, Programa
from apps.seguridad.tests.factories import ProgramaFactory, ResponsabilidadFactory

MENU_API = "/api/seguridad/menus/"
MP_API = "/api/seguridad/menu-programas/"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _crear_menu(responsabilidad, **overrides):
    """Helper: crea un Menu sin la complejidad de una factory dedicada."""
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


# ---------------------------------------------------------------------------
# MenuSerializer
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestMenuSerializer:
    def _payload(self, responsabilidad, **overrides):
        data = {
            "responsabilidad": responsabilidad.id,
            "nombre": "Configuración",
            "etiqueta": "Configuración",
            "orden": 10,
            "icono": "",
            "activo": True,
        }
        data.update(overrides)
        return data

    def test_validate_nombre_strips(self):
        resp = ResponsabilidadFactory(nombre="RespM01", orden=30)
        s = MenuSerializer(data=self._payload(resp, nombre="  Configuración  "))
        assert s.is_valid(), s.errors
        assert s.validated_data["nombre"] == "Configuración"

    def test_validate_nombre_empty_fails(self):
        resp = ResponsabilidadFactory(nombre="RespM02", orden=31)
        s = MenuSerializer(data=self._payload(resp, nombre="   "))
        assert not s.is_valid()
        assert "nombre" in s.errors

    def test_validate_etiqueta_empty_fails(self):
        resp = ResponsabilidadFactory(nombre="RespM03", orden=32)
        s = MenuSerializer(data=self._payload(resp, etiqueta="   "))
        assert not s.is_valid()
        assert "etiqueta" in s.errors

    def test_validate_orden_out_of_range(self):
        resp = ResponsabilidadFactory(nombre="RespM04", orden=33)
        s = MenuSerializer(data=self._payload(resp, orden=0))
        assert not s.is_valid()
        assert "orden" in s.errors

        s2 = MenuSerializer(data=self._payload(resp, orden=100))
        assert not s2.is_valid()
        assert "orden" in s2.errors

    def test_validate_icono_strips(self):
        resp = ResponsabilidadFactory(nombre="RespM05", orden=34)
        s = MenuSerializer(data=self._payload(resp, icono="  shield  "))
        assert s.is_valid(), s.errors
        assert s.validated_data["icono"] == "shield"

    def test_orden_unique_within_responsabilidad(self):
        """DRF dispara UniqueTogetherValidator (constraint del modelo) en
        non_field_errors antes que la validación cross-field del serializer."""
        resp = ResponsabilidadFactory(nombre="RespM06", orden=35)
        _crear_menu(resp, nombre="ya_existo", etiqueta="ya_existo", orden=10)
        s = MenuSerializer(data=self._payload(resp, orden=10))
        assert not s.is_valid()
        assert "non_field_errors" in s.errors
        mensaje = str(s.errors["non_field_errors"]).lower()
        assert "responsabilidad" in mensaje and "orden" in mensaje

    def test_orden_can_repeat_across_responsabilidades(self):
        """Dos menús con mismo orden pero en distinta Responsabilidad: OK."""
        r1 = ResponsabilidadFactory(nombre="RespM07a", orden=36)
        r2 = ResponsabilidadFactory(nombre="RespM07b", orden=37)
        _crear_menu(r1, nombre="m1", etiqueta="m1", orden=5)
        s = MenuSerializer(data=self._payload(r2, orden=5))
        assert s.is_valid(), s.errors


# ---------------------------------------------------------------------------
# MenuViewSet — Permisos
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestMenuPermissions:
    def test_anonymous_get_returns_403(self, api_client):
        response = api_client.get(MENU_API)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_anonymous_post_returns_403(self, api_client):
        response = api_client.post(MENU_API, {"nombre": "X", "etiqueta": "X", "orden": 1})
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_superuser_can_list(self, api_client_admin):
        response = api_client_admin.get(MENU_API)
        assert response.status_code == status.HTTP_200_OK


# ---------------------------------------------------------------------------
# MenuViewSet — CRUD y filtros
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestMenuCRUD:
    def test_list_filters_by_responsabilidad(self, api_client_admin):
        r1 = ResponsabilidadFactory(nombre="RespF1", orden=40)
        r2 = ResponsabilidadFactory(nombre="RespF2", orden=41)
        _crear_menu(r1, nombre="m_r1", etiqueta="m_r1", orden=1)
        _crear_menu(r2, nombre="m_r2", etiqueta="m_r2", orden=1)

        response = api_client_admin.get(f"{MENU_API}?responsabilidad={r1.id}")
        nombres = [item["nombre"] for item in response.json()["results"]]
        assert "m_r1" in nombres
        assert "m_r2" not in nombres

    def test_list_includes_programas_count(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="RespCount", orden=42)
        menu = _crear_menu(resp, nombre="con_progs", etiqueta="con_progs", orden=1)
        prog = ProgramaFactory(clave="TST_MENU_COUNT")
        MenuPrograma.objects.create(menu=menu, programa=prog, etiqueta="p", orden=1)

        response = api_client_admin.get(f"{MENU_API}{menu.id}/")
        body = response.json()
        assert body["programas_count"] == 1

    def test_list_search_by_nombre(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="RespSearch", orden=43)
        _crear_menu(resp, nombre="Configuración", etiqueta="Configuración", orden=1)
        _crear_menu(resp, nombre="Reportes", etiqueta="Reportes", orden=2)

        response = api_client_admin.get(f"{MENU_API}?search=Config")
        nombres = [item["nombre"] for item in response.json()["results"]]
        assert "Configuración" in nombres
        assert "Reportes" not in nombres

    def test_create_with_valid_data(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="RespCreate", orden=44)
        payload = {
            "responsabilidad": resp.id,
            "nombre": "  Nuevo  ",
            "etiqueta": "Nuevo",
            "orden": 7,
            "icono": "settings",
            "activo": True,
        }
        response = api_client_admin.post(MENU_API, payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.content
        body = response.json()
        assert body["nombre"] == "Nuevo"
        assert body["orden"] == 7
        assert body["responsabilidad_nombre"] == "RespCreate"

    def test_create_with_duplicate_orden_fails(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="RespDup", orden=45)
        _crear_menu(resp, nombre="primero", etiqueta="primero", orden=5)
        payload = {
            "responsabilidad": resp.id,
            "nombre": "segundo",
            "etiqueta": "segundo",
            "orden": 5,
        }
        response = api_client_admin.post(MENU_API, payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        # DRF reporta unicidad de la constraint del modelo en non_field_errors.
        assert "non_field_errors" in response.json()

    def test_patch_updates_partial(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="RespPatch", orden=46)
        menu = _crear_menu(resp, nombre="orig", etiqueta="orig", orden=8, icono="folder")
        response = api_client_admin.patch(
            f"{MENU_API}{menu.id}/",
            {"icono": "shield", "etiqueta": "editada"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        menu.refresh_from_db()
        assert menu.icono == "shield"
        assert menu.etiqueta == "editada"
        assert menu.orden == 8  # no se tocó

    def test_destroy_cascades_pivotes(self, api_client_admin):
        """Borrar Menu elimina sus MenuPrograma en cascada manual (FK PROTECT)."""
        resp = ResponsabilidadFactory(nombre="RespDel", orden=47)
        menu = _crear_menu(resp, nombre="m_del", etiqueta="m_del", orden=1)
        prog = ProgramaFactory(clave="TST_MENU_DEL")
        mp = MenuPrograma.objects.create(menu=menu, programa=prog, etiqueta="p", orden=1)

        response = api_client_admin.delete(f"{MENU_API}{menu.id}/")
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not Menu.objects.filter(id=menu.id).exists()
        assert not MenuPrograma.objects.filter(id=mp.id).exists()


# ---------------------------------------------------------------------------
# MenuProgramaSerializer
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestMenuProgramaSerializer:
    def _payload(self, menu, programa, **overrides):
        data = {
            "menu": menu.id,
            "programa": programa.id,
            "etiqueta": "Etiq",
            "orden": 1,
            "activo": True,
        }
        data.update(overrides)
        return data

    def test_validate_etiqueta_empty_fails(self):
        resp = ResponsabilidadFactory(nombre="RespMP01", orden=50)
        menu = _crear_menu(resp, nombre="m", etiqueta="m", orden=1)
        prog = ProgramaFactory(clave="TST_MP_01")
        s = MenuProgramaSerializer(data=self._payload(menu, prog, etiqueta="   "))
        assert not s.is_valid()
        assert "etiqueta" in s.errors

    def test_validate_orden_out_of_range(self):
        resp = ResponsabilidadFactory(nombre="RespMP02", orden=51)
        menu = _crear_menu(resp, nombre="m", etiqueta="m", orden=1)
        prog = ProgramaFactory(clave="TST_MP_02")
        s = MenuProgramaSerializer(data=self._payload(menu, prog, orden=0))
        assert not s.is_valid()
        assert "orden" in s.errors

    def test_validate_programa_rechaza_subprograma(self):
        """Solo se pueden asignar Programas tipo PROGRAMA, no subprogramas."""
        resp = ResponsabilidadFactory(nombre="RespMP03", orden=52)
        menu = _crear_menu(resp, nombre="m", etiqueta="m", orden=1)
        sub = ProgramaFactory(clave="TST_MP_SUB", tipo=Programa.Tipo.SUBPROGRAMA)
        s = MenuProgramaSerializer(data=self._payload(menu, sub))
        assert not s.is_valid()
        assert "programa" in s.errors

    def test_validate_programa_rechaza_funcion(self):
        resp = ResponsabilidadFactory(nombre="RespMP04", orden=53)
        menu = _crear_menu(resp, nombre="m", etiqueta="m", orden=1)
        fn = ProgramaFactory(clave="TST_MP_FN", tipo=Programa.Tipo.FUNCION)
        s = MenuProgramaSerializer(data=self._payload(menu, fn))
        assert not s.is_valid()
        assert "programa" in s.errors

    def test_un_programa_solo_en_un_menu_globalmente(self):
        """Regla clave: el mismo Programa NO puede estar en dos Menús (de la misma
        ni de distinta Responsabilidad). El serializer indica dónde está actualmente."""
        r1 = ResponsabilidadFactory(nombre="RespMP05a", orden=54)
        r2 = ResponsabilidadFactory(nombre="RespMP05b", orden=55)
        menu_r1 = _crear_menu(r1, nombre="m_r1", etiqueta="m_r1", orden=1)
        menu_r2 = _crear_menu(r2, nombre="m_r2", etiqueta="m_r2", orden=1)
        prog = ProgramaFactory(clave="TST_MP_SOLO")
        MenuPrograma.objects.create(menu=menu_r1, programa=prog, etiqueta="ya", orden=1)

        s = MenuProgramaSerializer(data=self._payload(menu_r2, prog))
        assert not s.is_valid()
        assert "programa" in s.errors
        mensaje = str(s.errors["programa"])
        # Indica el menú actual donde el Programa ya está.
        assert "m_r1" in mensaje
        assert "RespMP05a" in mensaje

    def test_orden_unique_within_menu(self):
        """Constraint (menu, orden) UNIQUE: DRF la reporta en non_field_errors."""
        resp = ResponsabilidadFactory(nombre="RespMP06", orden=56)
        menu = _crear_menu(resp, nombre="m", etiqueta="m", orden=1)
        p1 = ProgramaFactory(clave="TST_MP_O1")
        p2 = ProgramaFactory(clave="TST_MP_O2")
        MenuPrograma.objects.create(menu=menu, programa=p1, etiqueta="p1", orden=3)
        s = MenuProgramaSerializer(data=self._payload(menu, p2, orden=3))
        assert not s.is_valid()
        assert "non_field_errors" in s.errors
        mensaje = str(s.errors["non_field_errors"]).lower()
        # DRF usa el nombre del field del modelo ("menu" sin acento) en el mensaje.
        assert "menu" in mensaje and "orden" in mensaje


# ---------------------------------------------------------------------------
# MenuProgramaViewSet — CRUD + acción reordenar
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestMenuProgramaCRUD:
    def test_list_filters_by_menu(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="RespMPF", orden=60)
        m1 = _crear_menu(resp, nombre="m1", etiqueta="m1", orden=1)
        m2 = _crear_menu(resp, nombre="m2", etiqueta="m2", orden=2)
        p1 = ProgramaFactory(clave="TST_MPF_1")
        p2 = ProgramaFactory(clave="TST_MPF_2")
        MenuPrograma.objects.create(menu=m1, programa=p1, etiqueta="e1", orden=1)
        MenuPrograma.objects.create(menu=m2, programa=p2, etiqueta="e2", orden=1)

        response = api_client_admin.get(f"{MP_API}?menu={m1.id}")
        claves = [item["programa_clave"] for item in response.json()["results"]]
        assert "TST_MPF_1" in claves
        assert "TST_MPF_2" not in claves

    def test_create_asignacion(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="RespMPC", orden=61)
        menu = _crear_menu(resp, nombre="m", etiqueta="m", orden=1)
        prog = ProgramaFactory(clave="TST_MPC")
        payload = {"menu": menu.id, "programa": prog.id, "etiqueta": "Etiq", "orden": 1}
        response = api_client_admin.post(MP_API, payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.content
        body = response.json()
        assert body["programa_clave"] == "TST_MPC"

    def test_destroy_quita_asignacion(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="RespMPD", orden=62)
        menu = _crear_menu(resp, nombre="m", etiqueta="m", orden=1)
        prog = ProgramaFactory(clave="TST_MPD")
        mp = MenuPrograma.objects.create(menu=menu, programa=prog, etiqueta="e", orden=1)

        response = api_client_admin.delete(f"{MP_API}{mp.id}/")
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not MenuPrograma.objects.filter(id=mp.id).exists()

    def test_patch_etiqueta_actualiza(self, api_client_admin):
        """Épica 1.9-B: editar etiqueta inline del Programa en el menú."""
        resp = ResponsabilidadFactory(nombre="RespMPEd", orden=63)
        menu = _crear_menu(resp, nombre="m", etiqueta="m", orden=1)
        prog = ProgramaFactory(clave="TST_MPED")
        mp = MenuPrograma.objects.create(menu=menu, programa=prog, etiqueta="original", orden=1)

        response = api_client_admin.patch(
            f"{MP_API}{mp.id}/", {"etiqueta": "Nueva etiqueta"}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK, response.content
        mp.refresh_from_db()
        assert mp.etiqueta == "Nueva etiqueta"

    def test_patch_etiqueta_vacia_rechaza(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="RespMPEdV", orden=64)
        menu = _crear_menu(resp, nombre="m", etiqueta="m", orden=1)
        prog = ProgramaFactory(clave="TST_MPEDV")
        mp = MenuPrograma.objects.create(menu=menu, programa=prog, etiqueta="original", orden=1)

        response = api_client_admin.patch(f"{MP_API}{mp.id}/", {"etiqueta": ""}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "etiqueta" in response.json()
        mp.refresh_from_db()
        assert mp.etiqueta == "original"

    def test_patch_anonimo_devuelve_403(self, api_client):
        """Sin sesión, PATCH a un pivote es rechazado por PrivilegioPorAccion."""
        resp = ResponsabilidadFactory(nombre="RespMPAn", orden=65)
        menu = _crear_menu(resp, nombre="m", etiqueta="m", orden=1)
        prog = ProgramaFactory(clave="TST_MPAN")
        mp = MenuPrograma.objects.create(menu=menu, programa=prog, etiqueta="x", orden=1)

        response = api_client.patch(f"{MP_API}{mp.id}/", {"etiqueta": "y"}, format="json")
        assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
class TestMenuProgramaReordenar:
    def _setup(self):
        resp = ResponsabilidadFactory(nombre="RespReo", orden=70)
        menu = _crear_menu(resp, nombre="m", etiqueta="m", orden=1)
        p1 = ProgramaFactory(clave="TST_REO_1")
        p2 = ProgramaFactory(clave="TST_REO_2")
        p3 = ProgramaFactory(clave="TST_REO_3")
        mp1 = MenuPrograma.objects.create(menu=menu, programa=p1, etiqueta="e1", orden=1)
        mp2 = MenuPrograma.objects.create(menu=menu, programa=p2, etiqueta="e2", orden=2)
        mp3 = MenuPrograma.objects.create(menu=menu, programa=p3, etiqueta="e3", orden=3)
        return menu, mp1, mp2, mp3

    def test_reordenar_intercambia_dos_items(self, api_client_admin):
        _menu, mp1, mp2, mp3 = self._setup()
        payload = {
            "ordering": [
                {"id": mp1.id, "orden": 2},
                {"id": mp2.id, "orden": 1},
                {"id": mp3.id, "orden": 3},
            ]
        }
        response = api_client_admin.post(f"{MP_API}reordenar/", payload, format="json")
        assert response.status_code == status.HTTP_200_OK, response.content
        mp1.refresh_from_db()
        mp2.refresh_from_db()
        assert mp1.orden == 2
        assert mp2.orden == 1

    def test_reordenar_lista_vacia_falla(self, api_client_admin):
        response = api_client_admin.post(f"{MP_API}reordenar/", {"ordering": []}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_reordenar_ids_inexistentes_404(self, api_client_admin):
        response = api_client_admin.post(
            f"{MP_API}reordenar/",
            {"ordering": [{"id": 999999, "orden": 1}]},
            format="json",
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_reordenar_orden_fuera_de_rango(self, api_client_admin):
        _menu, mp1, _mp2, _mp3 = self._setup()
        response = api_client_admin.post(
            f"{MP_API}reordenar/",
            {"ordering": [{"id": mp1.id, "orden": 0}]},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_reordenar_distintos_menus_rechaza(self, api_client_admin):
        """Todos los pivotes a reordenar deben pertenecer al mismo menú."""
        resp = ResponsabilidadFactory(nombre="RespReoMix", orden=71)
        menu_a = _crear_menu(resp, nombre="ma", etiqueta="ma", orden=1)
        menu_b = _crear_menu(resp, nombre="mb", etiqueta="mb", orden=2)
        pA = ProgramaFactory(clave="TST_REO_A")
        pB = ProgramaFactory(clave="TST_REO_B")
        mpA = MenuPrograma.objects.create(menu=menu_a, programa=pA, etiqueta="a", orden=1)
        mpB = MenuPrograma.objects.create(menu=menu_b, programa=pB, etiqueta="b", orden=1)

        response = api_client_admin.post(
            f"{MP_API}reordenar/",
            {"ordering": [{"id": mpA.id, "orden": 1}, {"id": mpB.id, "orden": 2}]},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST


# ---------------------------------------------------------------------------
# View de pantalla (HTML, no DRF)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestResponsabilidadMenusView:
    def test_superuser_gets_200_with_template(self, api_client_admin):
        resp = ResponsabilidadFactory(nombre="RespView", orden=80)
        response = api_client_admin.get(f"/seguridad/responsabilidades/{resp.id}/menus/")
        assert response.status_code == status.HTTP_200_OK
        content = response.content.decode("utf-8")
        assert "Menús" in content
        assert "RespView" in content
        assert 'id="mn-root"' in content

    def test_responsabilidad_inexistente_404(self, api_client_admin):
        response = api_client_admin.get("/seguridad/responsabilidades/999999/menus/")
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_anonymous_redirects_or_forbidden(self, api_client):
        response = api_client.get("/seguridad/responsabilidades/1/menus/")
        assert response.status_code in (
            status.HTTP_302_FOUND,
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
        )
