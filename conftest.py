"""Fixtures globales para pytest. Primera vez que se escriben tests en OOS Sistemas (épica 1.25)."""

import pytest
from rest_framework.test import APIClient


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def privilegios_base(db):
    """Asegura los 5 Privilegios base (CONS/ALTA/MOD/DEL/EXP) en BD test.

    Necesario porque el PrivilegiosCacheMiddleware para superuser carga
    `Privilegio.objects.filter(activo=True)`. Sin registros, las verificaciones
    de permiso fallan incluso para superuser. En BD test fresca (--reuse-db
    crea una BD aparte) los Privilegios no están seed por migration, así que
    los crea este fixture.
    """
    from apps.seguridad.models import Privilegio

    privs = {}
    base = [
        ("CONS", "Consultar", True, 1),
        ("ALTA", "Alta", True, 2),
        ("MOD", "Modificar", True, 3),
        ("DEL", "Eliminar", True, 4),
        ("EXP", "Exportar", False, 5),
    ]
    for clave, nombre, es_base, orden in base:
        p, _ = Privilegio.objects.get_or_create(
            clave=clave,
            defaults={"nombre": nombre, "base": es_base, "orden": orden, "activo": True},
        )
        privs[clave] = p
    return privs


@pytest.fixture
def superuser(db, django_user_model):
    """Superuser para bypass de privilegios en tests de API."""
    return django_user_model.objects.create_superuser(
        username="admin_test",
        email="admin_test@oos.mx",
        password="Test1234!Strong",  # noqa: S106 — fixture de tests, no es secret real
        estado="active",
    )


@pytest.fixture
def api_client_admin(api_client, superuser, privilegios_base):
    """APIClient con login real (pasa por middlewares, incluye PrivilegiosCacheMiddleware).

    force_authenticate de DRF salta middlewares y rompe la verificación de
    PrivilegioPorAccion. force_login del Django test client sí dispara el stack.
    """
    api_client.force_login(superuser)
    return api_client


@pytest.fixture
def programas_auditados(db):
    """Crea los Programas que el registry de bitácora `MODELO_A_PROGRAMA` referencia.

    Sin estos Programas en BD, el handler `_post_save_handler` retorna sin
    registrar BitacoraAccion porque `_resolver_programa` devuelve None.
    Fixture global porque tests de varias apps verifican auditoría.
    """
    from apps.seguridad.auditoria import MODELO_A_PROGRAMA
    from apps.seguridad.models import Programa

    creados = {}
    for clave in set(MODELO_A_PROGRAMA.values()):
        prog, _ = Programa.objects.get_or_create(
            clave=clave,
            defaults={
                "nombre": clave.replace("_", " ").title(),
                "nombre_modulo": "Seguridad",
                "url_name": clave.lower(),
                "tipo": Programa.Tipo.PROGRAMA,
                "activo": True,
            },
        )
        creados[clave] = prog
    return creados
