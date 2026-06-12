"""Tests de BitacoraAccion (épica 1.22).

Cubre:
- Auto-log CRUD vía signals para modelos del registry (Usuario, TipoUsuario, Parametro).
- Sanitización de campos sensibles en datos_antes/datos_despues.
- log_accion() helper para acciones no-CRUD.
- Instrumentación del UsuarioViewSet (REENVIAR_LINK / INACTIVAR / REACTIVAR / RESETEAR_2FA).
- Modelos fuera del registry (Privilegio) NO se auditan automáticamente.
"""

from types import SimpleNamespace

import pytest
from rest_framework import status

from apps.accounts.models import TipoUsuario, Usuario
from apps.accounts.tests.factories import TipoUsuarioFactory, UsuarioFactory
from apps.seguridad.auditoria import log_accion
from apps.seguridad.models import BitacoraAccion, Parametro, Privilegio
from apps.seguridad.tests.factories import SegundoFactorFactory

USUARIOS_ENDPOINT = "/api/accounts/usuarios/"


# ---------------------------------------------------------------------------
# Auto-log CRUD vía signals (modelos del registry)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestAutoLogCreate:
    def test_crear_usuario_via_api_genera_create(
        self, api_client_admin, programas_auditados, privilegios_base
    ):
        tipo = TipoUsuarioFactory(clave="EMPLEADO_T22")
        payload = {
            "username": "nuevo_t22",
            "first_name": "Nora",
            "last_name": "Test",
            "email": "nuevo_t22@oos.mx",
            "tipo_usuario": tipo.id,
        }
        BitacoraAccion.objects.all().delete()

        response = api_client_admin.post(USUARIOS_ENDPOINT, payload, format="json")
        assert response.status_code == status.HTTP_201_CREATED, response.data

        entradas = BitacoraAccion.objects.filter(
            accion="CREATE", tabla_afectada=Usuario._meta.db_table
        )
        assert entradas.count() == 1
        entrada = entradas.first()
        assert entrada.datos_antes is None
        assert entrada.datos_despues is not None
        assert entrada.datos_despues["username"] == "nuevo_t22"
        assert entrada.registro_id == response.data["id"]

    def test_crear_tipo_usuario_via_api_genera_create(
        self, api_client_admin, programas_auditados, privilegios_base
    ):
        BitacoraAccion.objects.all().delete()
        response = api_client_admin.post(
            "/api/accounts/tipos-usuario/",
            {"clave": "AUDIT01", "nombre": "Auditado"},
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data

        entradas = BitacoraAccion.objects.filter(
            accion="CREATE", tabla_afectada=TipoUsuario._meta.db_table
        )
        assert entradas.count() == 1


@pytest.mark.django_db
class TestAutoLogUpdate:
    def test_editar_usuario_genera_update_con_datos_antes(
        self, api_client_admin, programas_auditados, privilegios_base
    ):
        tipo = TipoUsuarioFactory(clave="EMPLEADO_UPD")
        usuario = UsuarioFactory(username="editable_t22", first_name="Antes", tipo_usuario=tipo)
        BitacoraAccion.objects.all().delete()

        response = api_client_admin.patch(
            f"{USUARIOS_ENDPOINT}{usuario.id}/",
            {"first_name": "Después"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK, response.data

        entradas = BitacoraAccion.objects.filter(
            accion="UPDATE", tabla_afectada=Usuario._meta.db_table, registro_id=usuario.id
        )
        assert entradas.count() == 1
        entrada = entradas.first()
        assert entrada.datos_antes is not None
        assert entrada.datos_antes["first_name"] == "Antes"
        assert entrada.datos_despues["first_name"] == "Después"


@pytest.mark.django_db
class TestAutoLogDelete:
    def test_eliminar_tipo_usuario_genera_delete(
        self, api_client_admin, programas_auditados, privilegios_base
    ):
        tipo = TipoUsuarioFactory(clave="BORRAR_T22")
        tipo_id = tipo.id
        BitacoraAccion.objects.all().delete()

        response = api_client_admin.delete(f"/api/accounts/tipos-usuario/{tipo_id}/")
        assert response.status_code == status.HTTP_204_NO_CONTENT

        entradas = BitacoraAccion.objects.filter(
            accion="DELETE", tabla_afectada=TipoUsuario._meta.db_table, registro_id=tipo_id
        )
        assert entradas.count() == 1
        entrada = entradas.first()
        assert entrada.datos_antes is not None
        assert entrada.datos_antes["clave"] == "BORRAR_T22"


# ---------------------------------------------------------------------------
# Sanitización
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestSanitizacion:
    def test_campos_sensibles_se_reemplazan_por_asteriscos(
        self, api_client_admin, programas_auditados, privilegios_base
    ):
        tipo = TipoUsuarioFactory(clave="SAN_T22")
        payload = {
            "username": "sanitiz_t22",
            "first_name": "San",
            "last_name": "Itizar",
            "email": "sanitiz_t22@oos.mx",
            "tipo_usuario": tipo.id,
        }
        BitacoraAccion.objects.all().delete()
        api_client_admin.post(USUARIOS_ENDPOINT, payload, format="json")

        entrada = BitacoraAccion.objects.filter(
            accion="CREATE", tabla_afectada=Usuario._meta.db_table
        ).first()
        assert entrada is not None
        if "password" in entrada.datos_despues:
            assert entrada.datos_despues["password"] == "***"


# ---------------------------------------------------------------------------
# Modelos fuera del registry NO se auditan
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestAutoLogPrivilegio:
    """Privilegio se agregó al registry el 2026-06-03 (decisión al cerrar épica 1.27).

    Antes de esa fecha NO se auditaba; ahora SI se audita cualquier alta del catálogo
    de privilegios bajo el programa SEG_PRIVILEGIOS_LIST.
    """

    def test_crear_privilegio_genera_bitacora(
        self, api_client_admin, programas_auditados, privilegios_base
    ):
        from apps.seguridad.models import Programa

        Programa.objects.get_or_create(
            clave="SEG_PRIVILEGIOS_LIST",
            defaults={
                "nombre": "Privilegios",
                "nombre_modulo": "Seguridad",
                "url_name": "priv_list",
                "tipo": Programa.Tipo.PROGRAMA,
                "activo": True,
            },
        )
        BitacoraAccion.objects.all().delete()

        response = api_client_admin.post(
            "/api/seguridad/privilegios/",
            {"clave": "NUEVO_T22", "nombre": "Nuevo"},
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED

        entrada = BitacoraAccion.objects.filter(
            accion="CREATE", tabla_afectada=Privilegio._meta.db_table
        ).first()
        assert entrada is not None
        assert entrada.programa.clave == "SEG_PRIVILEGIOS_LIST"
        assert entrada.datos_despues["clave"] == "NUEVO_T22"


# ---------------------------------------------------------------------------
# Acciones custom del UsuarioViewSet
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestAccionesCustomUsuario:
    def _usuario_pendiente(self):
        tipo = TipoUsuarioFactory(clave="ACC_T22")
        return UsuarioFactory(username="custom_t22", estado="pending", tipo_usuario=tipo)

    def test_reenviar_link_genera_reenviar_link(
        self, api_client_admin, programas_auditados, privilegios_base
    ):
        usuario = self._usuario_pendiente()
        BitacoraAccion.objects.all().delete()

        response = api_client_admin.post(
            f"{USUARIOS_ENDPOINT}{usuario.id}/reenviar-link-activacion/"
        )
        assert response.status_code == status.HTTP_200_OK

        entradas = BitacoraAccion.objects.filter(accion="REENVIAR_LINK", registro_id=usuario.id)
        assert entradas.count() == 1

    def test_inactivar_genera_inactivar_con_motivo_en_descripcion(
        self, api_client_admin, programas_auditados, privilegios_base
    ):
        usuario = self._usuario_pendiente()
        BitacoraAccion.objects.all().delete()

        response = api_client_admin.post(
            f"{USUARIOS_ENDPOINT}{usuario.id}/inactivar/",
            {"motivo": "Renuncia voluntaria"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK

        entrada = BitacoraAccion.objects.filter(accion="INACTIVAR", registro_id=usuario.id).first()
        assert entrada is not None
        assert "Renuncia voluntaria" in entrada.descripcion

    def test_reactivar_genera_reactivar(
        self, api_client_admin, programas_auditados, privilegios_base
    ):
        usuario = self._usuario_pendiente()
        BitacoraAccion.objects.all().delete()

        response = api_client_admin.post(f"{USUARIOS_ENDPOINT}{usuario.id}/reactivar/")
        assert response.status_code == status.HTTP_200_OK

        entradas = BitacoraAccion.objects.filter(accion="REACTIVAR", registro_id=usuario.id)
        assert entradas.count() == 1

    def test_resetear_2fa_genera_resetear_2fa(
        self, api_client_admin, programas_auditados, privilegios_base
    ):
        usuario = self._usuario_pendiente()
        SegundoFactorFactory(usuario=usuario)
        BitacoraAccion.objects.all().delete()

        response = api_client_admin.post(
            f"{USUARIOS_ENDPOINT}{usuario.id}/resetear-2fa/",
            {"motivo": "Cambió de celular"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK

        entrada = BitacoraAccion.objects.filter(
            accion="RESETEAR_2FA", registro_id=usuario.id
        ).first()
        assert entrada is not None
        assert "Cambió de celular" in entrada.descripcion


# ---------------------------------------------------------------------------
# Helper log_accion()
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestLogAccionHelper:
    def test_log_accion_sin_request_no_revienta(self, programas_auditados, privilegios_base):
        log_accion(None, "SEG_USUARIOS_LIST", "EXPORT")
        assert BitacoraAccion.objects.count() == 0

    def test_log_accion_sin_usuario_autenticado_no_registra(
        self, programas_auditados, privilegios_base
    ):
        request = SimpleNamespace(
            user=SimpleNamespace(is_authenticated=False),
            META={},
            session=None,
        )
        log_accion(request, "SEG_USUARIOS_LIST", "EXPORT")
        assert BitacoraAccion.objects.count() == 0

    def test_log_accion_con_programa_inexistente_no_revienta(self, db, superuser, privilegios_base):
        request = SimpleNamespace(
            user=superuser,
            META={"REMOTE_ADDR": "127.0.0.1", "HTTP_USER_AGENT": "test"},
            session=None,
        )
        log_accion(request, "PROGRAMA_INEXISTENTE_XYZ", "EXPORT")
        assert BitacoraAccion.objects.count() == 0

    def test_log_accion_registra_con_descripcion(
        self, db, superuser, programas_auditados, privilegios_base
    ):
        request = SimpleNamespace(
            user=superuser,
            META={"REMOTE_ADDR": "10.0.0.1", "HTTP_USER_AGENT": "ut"},
            session=None,
        )
        log_accion(
            request,
            "SEG_USUARIOS_LIST",
            "EXPORT",
            descripcion="Exporté la lista a Excel",
            tabla_afectada="accounts_usuario",
        )
        entrada = BitacoraAccion.objects.get(accion="EXPORT")
        assert entrada.usuario == superuser
        assert entrada.descripcion == "Exporté la lista a Excel"
        assert entrada.ip == "10.0.0.1"


# ---------------------------------------------------------------------------
# Updates de "ruido" (last_login, intentos_fallidos, etc.) NO se auditan
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestUpdateDeRuidoNoSeAudita:
    def test_save_update_fields_last_login_no_genera_bitacora(
        self, programas_auditados, privilegios_base
    ):
        """Cuando Django actualiza `last_login` al hacer login, el save dispara
        post_save con update_fields=['last_login']. Eso NO debe generar UPDATE
        en la bitácora porque nadie modificó la pantalla.
        """
        tipo = TipoUsuarioFactory(clave="RUIDO_LL")
        usuario = UsuarioFactory(username="ruido_ll", tipo_usuario=tipo)
        BitacoraAccion.objects.all().delete()

        from django.utils import timezone

        usuario.last_login = timezone.now()
        usuario.save(update_fields=["last_login"])

        entradas = BitacoraAccion.objects.filter(
            tabla_afectada=Usuario._meta.db_table, registro_id=usuario.id
        )
        assert entradas.count() == 0

    def test_login_real_no_genera_update_de_usuario(
        self, api_client, django_user_model, programas_auditados, privilegios_base
    ):
        """Integración: hacer login NO debe dejar entradas UPDATE de Usuario
        (sí debe dejar LOGIN_OK en BitacoraAcceso, pero eso es otra tabla).
        """
        tipo = TipoUsuarioFactory(clave="LOGIN_FANT")
        django_user_model.objects.create_user(
            username="login_fantasma",
            email="login_fantasma@oos.mx",
            password="Test1234!Strong",
            estado="active",
            tipo_usuario=tipo,
        )
        BitacoraAccion.objects.all().delete()

        api_client.login(username="login_fantasma", password="Test1234!Strong")

        entradas_update = BitacoraAccion.objects.filter(
            accion="UPDATE", tabla_afectada=Usuario._meta.db_table
        )
        assert entradas_update.count() == 0


# ---------------------------------------------------------------------------
# Modelo Parametro (otro modelo del registry, valida que no es solo Usuario)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestAutoLogParametro:
    def test_actualizar_parametro_genera_update(
        self, api_client_admin, programas_auditados, privilegios_base
    ):
        param = Parametro.objects.create(
            clave="LOGIN_MAX_INTENTOS",
            nombre="Login: máximo intentos",
            valor="3",
            tipo_dato="int",
            categoria="login",
        )
        BitacoraAccion.objects.all().delete()

        response = api_client_admin.patch(
            f"/api/seguridad/parametros/{param.id}/",
            {"valor": "5"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK

        entrada = BitacoraAccion.objects.filter(
            accion="UPDATE", tabla_afectada=Parametro._meta.db_table, registro_id=param.id
        ).first()
        assert entrada is not None
        assert entrada.datos_antes["valor"] == "3"
        assert entrada.datos_despues["valor"] == "5"
