"""Tests del CRUD Programa (épica 1.27).

Cobertura:
  - Serializer: validate_clave (upper, regex, min 3, unicidad), validate_nombre,
    validate_nombre_modulo, validate_url_name, validate cross-tipo.
  - ViewSet: list (con counts annotated), retrieve, create, partial_update, destroy.
  - Permisos: anónimo → 403, superuser → OK vía middleware.
  - Filtros: ?activo=, ?tipo=, ?nombre_modulo=, ?search=, ?ordering=.
  - Tab PRIVS: privilegio_ids sync (alta, edit add/remove, FUNCION rechaza).
  - Tab SUBS: subprograma_ids sync (PROGRAMA OK, no-PROGRAMA rechaza, hijo no
    puede ser PROGRAMA, no autorreferencia).
  - View HTML: anon → 403/302, superuser → 200 con shell.
"""

import pytest
from rest_framework import status

from apps.seguridad.api.serializers import ProgramaSerializer
from apps.seguridad.models import (
    PrivilegioPrograma,
    Programa,
    Responsabilidad,
    ResponsabilidadUsuario,
    ResponsabilidadUsuarioPrivilegio,
    Subprograma,
)
from apps.seguridad.tests.factories import PrivilegioFactory, ProgramaFactory

ENDPOINT = "/api/seguridad/programas/"


# ---------------------------------------------------------------------------
# Serializer
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestProgramaSerializer:
    def _payload_base(self, **overrides):
        data = {
            "clave": "TST_PROG_X",
            "nombre": "Programa de prueba",
            "nombre_modulo": "test",
            "url_name": "test_x",
            "tipo": Programa.Tipo.PROGRAMA,
        }
        data.update(overrides)
        return data

    def test_validate_clave_uppercases_and_strips(self):
        s = ProgramaSerializer(data=self._payload_base(clave="  tst_x_aaa  "))
        assert s.is_valid(), s.errors
        assert s.validated_data["clave"] == "TST_X_AAA"

    def test_validate_clave_min_length(self):
        s = ProgramaSerializer(data=self._payload_base(clave="ab"))
        assert not s.is_valid()
        assert "clave" in s.errors

    def test_validate_clave_regex_rejects_invalid_chars(self):
        s = ProgramaSerializer(data=self._payload_base(clave="123_NUM"))
        assert not s.is_valid()
        assert "clave" in s.errors

    def test_validate_clave_unique(self):
        ProgramaFactory(clave="DUPL_PROG")
        s = ProgramaSerializer(data=self._payload_base(clave="DUPL_PROG"))
        assert not s.is_valid()
        assert "clave" in s.errors

    def test_validate_nombre_empty_fails(self):
        s = ProgramaSerializer(data=self._payload_base(nombre="   "))
        assert not s.is_valid()
        assert "nombre" in s.errors

    def test_validate_nombre_modulo_empty_fails(self):
        s = ProgramaSerializer(data=self._payload_base(nombre_modulo=""))
        assert not s.is_valid()
        assert "nombre_modulo" in s.errors

    def test_validate_url_name_empty_fails(self):
        s = ProgramaSerializer(data=self._payload_base(url_name=""))
        assert not s.is_valid()
        assert "url_name" in s.errors

    def test_funcion_rechaza_privilegios(self):
        priv = PrivilegioFactory(clave="TSTPRIV1")
        s = ProgramaSerializer(
            data=self._payload_base(
                clave="TST_FN_NOPRIV",
                tipo=Programa.Tipo.FUNCION,
                privilegio_ids=[priv.id],
            )
        )
        assert not s.is_valid()
        assert "privilegio_ids" in s.errors

    def test_subprograma_no_acepta_hijos(self):
        hijo = ProgramaFactory(clave="TST_HIJO1", tipo=Programa.Tipo.SUBPROGRAMA)
        s = ProgramaSerializer(
            data=self._payload_base(
                clave="TST_NOSUB",
                tipo=Programa.Tipo.SUBPROGRAMA,
                subprograma_ids=[hijo.id],
            )
        )
        assert not s.is_valid()
        assert "subprograma_ids" in s.errors

    def test_subprograma_id_que_es_programa_rechaza(self):
        otro = ProgramaFactory(clave="TST_PROG_OTRO", tipo=Programa.Tipo.PROGRAMA)
        s = ProgramaSerializer(data=self._payload_base(subprograma_ids=[otro.id]))
        assert not s.is_valid()
        assert "subprograma_ids" in s.errors


# ---------------------------------------------------------------------------
# Permisos
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestProgramaPermissions:
    def test_anonymous_get_returns_403(self, api_client):
        response = api_client.get(ENDPOINT)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_anonymous_post_returns_403(self, api_client):
        response = api_client.post(
            ENDPOINT,
            {"clave": "TST_X_Z", "nombre": "X", "nombre_modulo": "x", "url_name": "x"},
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_superuser_can_list(self, api_client_admin):
        response = api_client_admin.get(ENDPOINT)
        assert response.status_code == status.HTTP_200_OK


# ---------------------------------------------------------------------------
# CRUD básico
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestProgramaCRUD:
    def test_list_returns_counts_annotated(self, api_client_admin):
        prog = ProgramaFactory(clave="TST_CNT_PADRE", tipo=Programa.Tipo.PROGRAMA)
        priv = PrivilegioFactory(clave="TSTCNT1")
        PrivilegioPrograma.objects.create(programa=prog, privilegio=priv)
        hijo = ProgramaFactory(clave="TST_CNT_HIJO", tipo=Programa.Tipo.SUBPROGRAMA)
        Subprograma.objects.create(programa_padre=prog, programa_hijo=hijo)
        response = api_client_admin.get(f"{ENDPOINT}?search=TST_CNT_PADRE")
        assert response.status_code == status.HTTP_200_OK
        items = response.json()["results"]
        match = [it for it in items if it["clave"] == "TST_CNT_PADRE"]
        assert match
        assert match[0]["privilegios_count"] == 1
        assert match[0]["subprogramas_count"] == 1

    def test_list_filters_activo(self, api_client_admin):
        ProgramaFactory(clave="TST_FA_OK", activo=True)
        ProgramaFactory(clave="TST_FA_NO", activo=False)
        response = api_client_admin.get(f"{ENDPOINT}?activo=true&search=TST_FA")
        claves = [item["clave"] for item in response.json()["results"]]
        assert "TST_FA_OK" in claves
        assert "TST_FA_NO" not in claves

    def test_list_filters_tipo(self, api_client_admin):
        ProgramaFactory(clave="TST_FT_PROG", tipo=Programa.Tipo.PROGRAMA)
        ProgramaFactory(clave="TST_FT_SUB", tipo=Programa.Tipo.SUBPROGRAMA)
        response = api_client_admin.get(f"{ENDPOINT}?tipo=1&search=TST_FT")
        claves = [item["clave"] for item in response.json()["results"]]
        assert "TST_FT_SUB" in claves
        assert "TST_FT_PROG" not in claves

    def test_list_search_busca_en_url_name(self, api_client_admin):
        ProgramaFactory(clave="TST_SU_AAA", url_name="custom_url_aaa_search")
        ProgramaFactory(clave="TST_SU_BBB", url_name="otro")
        response = api_client_admin.get(f"{ENDPOINT}?search=aaa_search")
        claves = [item["clave"] for item in response.json()["results"]]
        assert "TST_SU_AAA" in claves
        assert "TST_SU_BBB" not in claves

    def test_create_basico(self, api_client_admin):
        payload = {
            "clave": "tst_create_ok",
            "nombre": "Crear OK",
            "descripcion": "desc",
            "nombre_modulo": "test",
            "url_name": "test_create_ok",
            "tipo": Programa.Tipo.PROGRAMA,
            "activo": True,
        }
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.content
        body = response.json()
        assert body["clave"] == "TST_CREATE_OK"  # se mayúsculiza
        assert Programa.objects.filter(clave="TST_CREATE_OK").exists()

    def test_create_con_privilegios_sincroniza(self, api_client_admin):
        priv1 = PrivilegioFactory(clave="TSTSYN1")
        priv2 = PrivilegioFactory(clave="TSTSYN2")
        payload = {
            "clave": "TST_SYN_NEW",
            "nombre": "Sync nuevo",
            "nombre_modulo": "test",
            "url_name": "sync_new",
            "tipo": Programa.Tipo.PROGRAMA,
            "privilegio_ids": [priv1.id, priv2.id],
        }
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.content
        prog = Programa.objects.get(clave="TST_SYN_NEW")
        assert prog.privilegios.count() == 2
        assert set(prog.privilegios.values_list("privilegio__clave", flat=True)) == {
            "TSTSYN1",
            "TSTSYN2",
        }

    def test_patch_actualiza_privilegios_diff(self, api_client_admin):
        prog = ProgramaFactory(clave="TST_DIFF", tipo=Programa.Tipo.PROGRAMA)
        priv1 = PrivilegioFactory(clave="TSTDIFF1")
        priv2 = PrivilegioFactory(clave="TSTDIFF2")
        priv3 = PrivilegioFactory(clave="TSTDIFF3")
        PrivilegioPrograma.objects.create(programa=prog, privilegio=priv1)
        PrivilegioPrograma.objects.create(programa=prog, privilegio=priv2)
        response = api_client_admin.patch(
            f"{ENDPOINT}{prog.id}/",
            {"privilegio_ids": [priv2.id, priv3.id]},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK, response.content
        prog.refresh_from_db()
        claves = set(prog.privilegios.values_list("privilegio__clave", flat=True))
        assert claves == {"TSTDIFF2", "TSTDIFF3"}

    def test_create_con_subprogramas_sincroniza(self, api_client_admin):
        hijo1 = ProgramaFactory(clave="TST_HIJO_A", tipo=Programa.Tipo.SUBPROGRAMA)
        hijo2 = ProgramaFactory(clave="TST_HIJO_B", tipo=Programa.Tipo.FUNCION)
        payload = {
            "clave": "TST_PADRE_NEW",
            "nombre": "Padre nuevo",
            "nombre_modulo": "test",
            "url_name": "padre_new",
            "tipo": Programa.Tipo.PROGRAMA,
            "subprograma_ids": [hijo1.id, hijo2.id],
        }
        response = api_client_admin.post(ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.content
        prog = Programa.objects.get(clave="TST_PADRE_NEW")
        assert prog.subprogramas.count() == 2

    def test_patch_no_autorreferencia(self, api_client_admin):
        prog = ProgramaFactory(clave="TST_AUTO", tipo=Programa.Tipo.PROGRAMA)
        response = api_client_admin.patch(
            f"{ENDPOINT}{prog.id}/",
            {"subprograma_ids": [prog.id]},
            format="json",
        )
        # El validate marca como inválido por tipo PROGRAMA (no se acepta como hijo).
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "subprograma_ids" in response.json()

    def test_patch_partial(self, api_client_admin):
        prog = ProgramaFactory(clave="TST_PATCH", nombre="Original")
        response = api_client_admin.patch(
            f"{ENDPOINT}{prog.id}/",
            {"nombre": "Editado"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        prog.refresh_from_db()
        assert prog.nombre == "Editado"

    def test_destroy_remueve(self, api_client_admin):
        prog = ProgramaFactory(clave="TST_DESTROY")
        response = api_client_admin.delete(f"{ENDPOINT}{prog.id}/")
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not Programa.objects.filter(id=prog.id).exists()


# ---------------------------------------------------------------------------
# Action priv-usages (consulta preventiva antes de quitar privilegios)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestPrivUsagesAction:
    def test_query_param_faltante_es_400(self, api_client_admin):
        prog = ProgramaFactory(clave="TST_PU_NOPARAM")
        response = api_client_admin.get(f"{ENDPOINT}{prog.id}/priv-usages/")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_query_param_invalido_es_400(self, api_client_admin):
        prog = ProgramaFactory(clave="TST_PU_BADPARAM")
        response = api_client_admin.get(f"{ENDPOINT}{prog.id}/priv-usages/?privilegio_id=abc")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_privilegio_no_asignado_al_programa_retorna_count_0(self, api_client_admin):
        prog = ProgramaFactory(clave="TST_PU_NOPP")
        priv = PrivilegioFactory(clave="TSTPU1")
        # No hay PrivilegioPrograma para este par; sin embargo el endpoint no debe fallar.
        response = api_client_admin.get(f"{ENDPOINT}{prog.id}/priv-usages/?privilegio_id={priv.id}")
        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body["count"] == 0
        assert body["sample"] == []

    def test_privilegio_asignado_sin_uso_retorna_count_0(self, api_client_admin):
        prog = ProgramaFactory(clave="TST_PU_NOUSE")
        priv = PrivilegioFactory(clave="TSTPU2")
        PrivilegioPrograma.objects.create(programa=prog, privilegio=priv)
        response = api_client_admin.get(f"{ENDPOINT}{prog.id}/priv-usages/?privilegio_id={priv.id}")
        assert response.status_code == status.HTTP_200_OK
        assert response.json()["count"] == 0

    def test_privilegio_en_uso_retorna_count_y_sample(self, api_client_admin, django_user_model):
        prog = ProgramaFactory(clave="TST_PU_USE", nombre="Programa con uso")
        priv = PrivilegioFactory(clave="TSTPU3", nombre="Pruebauso")
        pp = PrivilegioPrograma.objects.create(programa=prog, privilegio=priv)

        resp = Responsabilidad.objects.create(
            nombre="Resp PU", descripcion="", orden=88, icono="shield"
        )
        usuario = django_user_model.objects.create_user(
            username="pu_user", email="pu_user@oos.mx", password="x"
        )
        ru = ResponsabilidadUsuario.objects.create(usuario=usuario, responsabilidad=resp)
        ResponsabilidadUsuarioPrivilegio.objects.create(
            responsabilidad_usuario=ru, privilegio_programa=pp
        )

        response = api_client_admin.get(f"{ENDPOINT}{prog.id}/priv-usages/?privilegio_id={priv.id}")
        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body["count"] == 1
        assert len(body["sample"]) == 1
        assert body["sample"][0]["responsabilidad"] == "Resp PU"
        assert "pu_user" in body["sample"][0]["usuario"]


# ---------------------------------------------------------------------------
# View HTML
# ---------------------------------------------------------------------------


PANTALLA_URL = "/seguridad/programas/"


@pytest.mark.django_db
class TestProgramaListView:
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
        assert "Programas" in content
        assert 'id="pg-grid"' in content
        assert 'id="pg-panel"' in content
        # Las tabs del slideover
        assert 'data-tab="datos"' in content
        assert 'data-tab="privs"' in content
        assert 'data-tab="subs"' in content
