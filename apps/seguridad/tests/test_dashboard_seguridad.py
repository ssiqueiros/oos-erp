"""Tests del Dashboard del módulo Seguridad — épica 1.24.

Cobertura:
  - Permisos: anónimo → 403, superuser → 200.
  - View HTML: greeting según hora, render correcto.
  - Payload del endpoint /resumen/: keys esperadas y shape.
  - Cálculos: usuarios activos, intentos 24h, cobertura 2FA,
    password próximos a caducar, distribución por tipo de usuario,
    pendientes de activación, intentos sospechosos, bitácora reciente.
  - Buckets de logins 7d (siempre 7, etiquetados con día corto es-MX).
"""

from datetime import datetime, time, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.utils import timezone

import pytest
from rest_framework import status

from apps.accounts.models import TipoUsuario
from apps.seguridad.models import BitacoraAcceso, BitacoraAccion, Programa
from apps.seguridad.tests.factories import SegundoFactorFactory

ENDPOINT = "/api/seguridad/dashboard-seguridad/resumen/"
URL_VIEW = "/seguridad/dashboard/"

User = get_user_model()


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def programa_dashboard(db, privilegios_base):
    """El Programa SEG_DASHBOARD_LIST debe existir para que el viewset autorice.

    Depende de `privilegios_base` porque sin Privilegios en BD test el
    bypass de superuser del PrivilegiosCacheMiddleware regresa un set vacío
    y la verificación de CONS falla con 403.
    """
    prog, _ = Programa.objects.get_or_create(
        clave="SEG_DASHBOARD_LIST",
        defaults={
            "nombre": "Dashboard del módulo Seguridad",
            "nombre_modulo": "Seguridad",
            "url_name": "seguridad:dashboard_seguridad",
            "tipo": Programa.Tipo.PROGRAMA,
            "activo": True,
        },
    )
    return prog


@pytest.fixture
def tipo_admin(db):
    t, _ = TipoUsuario.objects.get_or_create(
        clave="ADMIN",
        defaults={"nombre": "Administrador", "color": "danger"},
    )
    return t


@pytest.fixture
def tipo_empleado(db):
    t, _ = TipoUsuario.objects.get_or_create(
        clave="EMPLEADO",
        defaults={"nombre": "Empleado", "color": "success"},
    )
    return t


def _crear_acceso(tipo, usuario=None, ip="192.168.1.1", motivo="", username_intentado=None):
    return BitacoraAcceso.objects.create(
        usuario=usuario,
        tipo=tipo,
        username_intentado=username_intentado or (usuario.username if usuario else "anon"),
        ip=ip,
        motivo=motivo,
        # Valor obvio de test (gitleaks-safe). Igual que test_bitacora_acceso_api.
        session_key="test-session-fixture",
        user_agent="Mozilla/5.0 Test",
    )


def _hacer_pasado(obj, **delta_kwargs):
    """Force-set fecha_hora retroactiva (auto_now_add no permite override en create)."""
    nueva = timezone.now() - timedelta(**delta_kwargs)
    type(obj).objects.filter(pk=obj.pk).update(fecha_hora=nueva)
    obj.refresh_from_db()
    return obj


# ---------------------------------------------------------------------------
# Permisos
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestDashboardSeguridadPermissions:
    def test_anonymous_get_endpoint_returns_403(self, api_client, programa_dashboard):
        response = api_client.get(ENDPOINT)
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_superuser_get_endpoint_returns_200(self, api_client_admin, programa_dashboard):
        response = api_client_admin.get(ENDPOINT)
        assert response.status_code == status.HTTP_200_OK

    def test_anonymous_get_html_redirects_to_login(self, client, programa_dashboard):
        response = client.get(URL_VIEW)
        # @login_required redirige a /accounts/login/?next=...
        assert response.status_code in (302, 301)

    def test_superuser_get_html_renders_200(self, client, superuser, programa_dashboard):
        client.force_login(superuser)
        response = client.get(URL_VIEW)
        assert response.status_code == 200
        assert b"M\xc3\xb3dulo de" in response.content  # "Módulo de" en utf-8
        assert b"Dashboard del m\xc3\xb3dulo Seguridad" in response.content


# ---------------------------------------------------------------------------
# View HTML — greeting según hora
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestGreeting:
    @pytest.mark.parametrize(
        "hora, esperado",
        [
            (6, "Buenos días"),
            (11, "Buenos días"),
            (12, "Buenas tardes"),
            (18, "Buenas tardes"),
            (19, "Buenas noches"),
            (23, "Buenas noches"),
        ],
    )
    def test_greeting_por_hora(self, client, superuser, programa_dashboard, hora, esperado):
        client.force_login(superuser)
        fake_now = timezone.make_aware(
            datetime.combine(timezone.now().date(), time(hora, 30)),
            timezone.get_current_timezone(),
        )
        with patch("apps.seguridad.views.timezone.localtime", return_value=fake_now):
            response = client.get(URL_VIEW)
        assert response.status_code == 200
        assert esperado.encode("utf-8") in response.content


# ---------------------------------------------------------------------------
# Payload shape
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestPayloadShape:
    def test_resumen_devuelve_keys_esperadas(self, api_client_admin, programa_dashboard):
        response = api_client_admin.get(ENDPOINT)
        body = response.json()
        assert set(body.keys()) == {
            "kpis",
            "logins_7d",
            "distribucion_tipo_usuario",
            "pendientes_activacion",
            "intentos_sospechosos_24h",
            "bitacora_reciente",
        }
        assert set(body["kpis"].keys()) == {
            "usuarios_activos",
            "sesiones_activas",
            "intentos_fallidos_24h",
            "cobertura_2fa",
            "password_proximos_caducar",
        }
        for kpi in body["kpis"].values():
            assert "valor" in kpi
            assert "delta_label" in kpi
            assert "delta_dir" in kpi


# ---------------------------------------------------------------------------
# KPIs
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestKpiUsuariosActivos:
    def test_solo_cuenta_estado_active(self, api_client_admin, programa_dashboard, tipo_empleado):
        User.objects.create_user(username="u1", password="x", estado="active")
        User.objects.create_user(username="u2", password="x", estado="active")
        User.objects.create_user(username="u3", password="x", estado="pending")
        User.objects.create_user(username="u4", password="x", estado="inactive")
        response = api_client_admin.get(ENDPOINT)
        # admin_test (superuser fixture) también es active → 3 activos
        assert response.json()["kpis"]["usuarios_activos"]["valor"] == 3


@pytest.mark.django_db
class TestKpiIntentosFallidos24h:
    def test_solo_cuenta_login_fallido_ultimas_24h(self, api_client_admin, programa_dashboard):
        u = User.objects.create_user(username="atacado", password="x", estado="active")
        # 3 fallidos recientes + 2 OK recientes (no cuentan) + 1 fallido viejo (no cuenta)
        for _ in range(3):
            _crear_acceso(BitacoraAcceso.Tipo.LOGIN_FALLIDO, u)
        for _ in range(2):
            _crear_acceso(BitacoraAcceso.Tipo.LOGIN_OK, u)
        viejo = _crear_acceso(BitacoraAcceso.Tipo.LOGIN_FALLIDO, u)
        _hacer_pasado(viejo, days=2)

        response = api_client_admin.get(ENDPOINT)
        assert response.json()["kpis"]["intentos_fallidos_24h"]["valor"] == 3


@pytest.mark.django_db
class TestKpiCobertura2FA:
    def test_porcentaje_y_alerta_alta_priv(
        self, api_client_admin, programa_dashboard, tipo_admin, tipo_empleado
    ):
        # 4 usuarios activos: 2 ADMIN (1 con 2FA, 1 sin) + 2 EMPLEADO (1 con, 1 sin)
        # Total activos incluye admin_test del fixture (sin 2FA, sin tipo) = 5
        a1 = User.objects.create_user(
            username="admin1", password="x", estado="active", tipo_usuario=tipo_admin
        )
        # admin2 sin 2FA → debe disparar la alerta "1 ADMIN/DIRECTOR sin 2FA".
        User.objects.create_user(
            username="admin2", password="x", estado="active", tipo_usuario=tipo_admin
        )
        e1 = User.objects.create_user(
            username="emp1", password="x", estado="active", tipo_usuario=tipo_empleado
        )
        User.objects.create_user(
            username="emp2", password="x", estado="active", tipo_usuario=tipo_empleado
        )
        SegundoFactorFactory(usuario=a1, activo=True)
        SegundoFactorFactory(usuario=e1, activo=True)

        response = api_client_admin.get(ENDPOINT)
        kpi = response.json()["kpis"]["cobertura_2fa"]
        # 2 con 2FA de 5 activos = 40%
        assert kpi["valor"] == "40%"
        # admin2 es el único ADMIN/DIRECTOR sin 2FA (admin_test no tiene tipo_usuario)
        assert "1 ADMIN/DIRECTOR sin 2FA" in kpi["delta_label"]
        assert kpi["delta_dir"] == "alert"


@pytest.mark.django_db
class TestKpiPasswordProximosCaducar:
    def test_cuenta_dentro_de_ventana_de_aviso(self, api_client_admin, programa_dashboard):
        tipo, _ = TipoUsuario.objects.update_or_create(
            clave="DIRECTOR",
            defaults={
                "nombre": "Director",
                "dias_caducidad_password": 90,
                "dias_aviso_caducidad": 7,
            },
        )
        now = timezone.now()
        # Dentro de ventana (cambió hace 85 días, vence en 5, aviso es 7)
        u_dentro = User.objects.create_user(
            username="dentro", password="x", estado="active", tipo_usuario=tipo
        )
        u_dentro.fecha_ultimo_cambio_password = now - timedelta(days=85)
        u_dentro.save()
        # Fuera (cambió hace 10 días — todavía no entra en aviso)
        u_fuera = User.objects.create_user(
            username="fuera", password="x", estado="active", tipo_usuario=tipo
        )
        u_fuera.fecha_ultimo_cambio_password = now - timedelta(days=10)
        u_fuera.save()
        # Ya venció (cambió hace 95 días — fuera de la ventana, ya pasó)
        u_vencido = User.objects.create_user(
            username="vencido", password="x", estado="active", tipo_usuario=tipo
        )
        u_vencido.fecha_ultimo_cambio_password = now - timedelta(days=95)
        u_vencido.save()

        response = api_client_admin.get(ENDPOINT)
        assert response.json()["kpis"]["password_proximos_caducar"]["valor"] == 1


# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestLogins7d:
    def test_siempre_7_buckets(self, api_client_admin, programa_dashboard):
        response = api_client_admin.get(ENDPOINT)
        buckets = response.json()["logins_7d"]
        assert len(buckets) == 7
        # Cada bucket tiene la estructura esperada
        for b in buckets:
            assert set(b.keys()) == {"dia", "fecha_iso", "exitosos", "fallidos"}

    def test_agrupa_por_dia_local(self, api_client_admin, programa_dashboard):
        u = User.objects.create_user(username="logueador", password="x", estado="active")
        _crear_acceso(BitacoraAcceso.Tipo.LOGIN_OK, u)
        _crear_acceso(BitacoraAcceso.Tipo.LOGIN_OK, u)
        _crear_acceso(BitacoraAcceso.Tipo.LOGIN_FALLIDO, u)
        response = api_client_admin.get(ENDPOINT)
        buckets = response.json()["logins_7d"]
        hoy = buckets[-1]  # último bucket = hoy
        assert hoy["exitosos"] >= 2
        assert hoy["fallidos"] >= 1


@pytest.mark.django_db
class TestDistribucionTipoUsuario:
    def test_solo_activos_con_tipo(
        self, api_client_admin, programa_dashboard, tipo_admin, tipo_empleado
    ):
        User.objects.create_user(
            username="a", password="x", estado="active", tipo_usuario=tipo_admin
        )
        User.objects.create_user(
            username="e1", password="x", estado="active", tipo_usuario=tipo_empleado
        )
        User.objects.create_user(
            username="e2", password="x", estado="active", tipo_usuario=tipo_empleado
        )
        # Pending (excluido) y sin tipo (excluido)
        User.objects.create_user(
            username="p", password="x", estado="pending", tipo_usuario=tipo_admin
        )

        response = api_client_admin.get(ENDPOINT)
        dist = response.json()["distribucion_tipo_usuario"]
        por_clave = {d["clave"]: d["count"] for d in dist}
        assert por_clave.get("ADMIN") == 1
        assert por_clave.get("EMPLEADO") == 2
        # Ordenado por count desc
        assert dist[0]["count"] >= dist[-1]["count"]


# ---------------------------------------------------------------------------
# Listas
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestPendientesActivacion:
    def test_solo_pendientes_top5(self, api_client_admin, programa_dashboard):
        for i in range(7):
            User.objects.create_user(
                username=f"p{i}",
                email=f"p{i}@oos.mx",
                password="x",
                estado="pending",
            )
        response = api_client_admin.get(ENDPOINT)
        pendientes = response.json()["pendientes_activacion"]
        assert len(pendientes) == 5
        for p in pendientes:
            assert "username" in p
            assert "nombre_completo" in p
            assert "email" in p
            assert "hace" in p
            assert "expira_pronto" in p

    def test_expira_pronto_flag(self, api_client_admin, programa_dashboard):
        now = timezone.now()
        u = User.objects.create_user(
            username="pep",
            email="pep@oos.mx",
            password="x",
            estado="pending",
        )
        u.fecha_link_activacion = now - timedelta(hours=2)
        u.link_activacion_expira = now + timedelta(hours=12)
        u.save()
        response = api_client_admin.get(ENDPOINT)
        pendientes = response.json()["pendientes_activacion"]
        assert any(p["username"] == "pep" and p["expira_pronto"] for p in pendientes)


@pytest.mark.django_db
class TestIntentosSospechosos:
    def test_agrupa_por_ip_y_username_count_minimo_2(self, api_client_admin, programa_dashboard):
        # Grupo A: 3 intentos misma IP/usuario → entra
        for _ in range(3):
            _crear_acceso(
                BitacoraAcceso.Tipo.LOGIN_FALLIDO,
                ip="10.0.0.1",
                username_intentado="atacado",
                motivo="Contraseña incorrecta",
            )
        # Grupo B: 1 intento solo → NO entra (count < 2)
        _crear_acceso(
            BitacoraAcceso.Tipo.LOGIN_FALLIDO,
            ip="10.0.0.2",
            username_intentado="otro",
        )
        # Grupo C: 2 intentos otra IP → entra
        for _ in range(2):
            _crear_acceso(
                BitacoraAcceso.Tipo.LOGIN_FALLIDO,
                ip="10.0.0.3",
                username_intentado="—",
            )

        response = api_client_admin.get(ENDPOINT)
        sospechosos = response.json()["intentos_sospechosos_24h"]
        ips = {s["ip"] for s in sospechosos}
        assert "10.0.0.1" in ips
        assert "10.0.0.3" in ips
        assert "10.0.0.2" not in ips
        # Ordenado por count desc → grupo A primero
        assert sospechosos[0]["ip"] == "10.0.0.1"
        assert sospechosos[0]["intentos"] == 3


@pytest.mark.django_db
class TestBitacoraReciente:
    def test_top6_severity_warn_para_acciones_destructivas(
        self, api_client_admin, programa_dashboard, superuser
    ):
        prog = Programa.objects.create(
            clave="TST_AUDIT",
            nombre="Auditoría test",
            nombre_modulo="Seguridad",
            url_name="x",
        )
        # Acción info (UPDATE)
        BitacoraAccion.objects.create(
            usuario=superuser, programa=prog, accion=BitacoraAccion.Accion.UPDATE
        )
        # Acción warn (DELETE)
        BitacoraAccion.objects.create(
            usuario=superuser, programa=prog, accion=BitacoraAccion.Accion.DELETE
        )
        # Acción warn (RESETEAR_2FA)
        BitacoraAccion.objects.create(
            usuario=superuser, programa=prog, accion=BitacoraAccion.Accion.RESETEAR_2FA
        )

        response = api_client_admin.get(ENDPOINT)
        eventos = response.json()["bitacora_reciente"]
        assert len(eventos) <= 6
        sev_por_accion = {e["accion_legible"]: e["severity"] for e in eventos}
        assert sev_por_accion.get("eliminar") == "warn"
        assert sev_por_accion.get("resetear 2fa") == "warn"
        assert sev_por_accion.get("modificar") == "info"
