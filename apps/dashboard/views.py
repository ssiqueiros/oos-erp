from typing import TypedDict

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render


class CrumbDict(TypedDict, total=False):
    label: str
    url: str  # opcional: el crumb actual (último) no lleva URL


class PlaceholderConfig(TypedDict):
    title: str
    icon_name: str
    phase: str
    desc: str
    crumbs: list[CrumbDict]


@login_required
def home(request: HttpRequest) -> HttpResponse:
    """Página de inicio. Se reemplaza por dashboard real en Épica 1.7."""
    context = {
        "crumbs": [{"label": "Inicio"}, {"label": "Dashboard"}],
    }
    return render(request, "dashboard/index.html", context)


# Configuración de pantallas placeholder por ruta.
# Cada entrada define el título, icono Lucide, descripción y fase en que se construye.
PLACEHOLDER_SCREENS: dict[str, PlaceholderConfig] = {
    "seguridad/usuarios": {
        "title": "Usuarios",
        "icon_name": "shield",
        "phase": "Fase 1 — Seguridad",
        "desc": "Catálogo de usuarios del sistema, con roles, sucursales asignadas y privilegios.",
        "crumbs": [{"label": "Inicio", "url": "/"}, {"label": "Seguridad"}, {"label": "Usuarios"}],
    },
    "seguridad/roles": {
        "title": "Roles y permisos",
        "icon_name": "shield",
        "phase": "Fase 1 — Seguridad",
        "desc": "Definición de responsabilidades y matriz de privilegios por programa.",
        "crumbs": [
            {"label": "Inicio", "url": "/"},
            {"label": "Seguridad"},
            {"label": "Roles y permisos"},
        ],
    },
    "seguridad/programas": {
        "title": "Programas del sistema",
        "icon_name": "cube",
        "phase": "Fase 1 — Seguridad",
        "desc": "Pantallas y módulos registrados con su URL y privilegios asociados.",
        "crumbs": [{"label": "Inicio", "url": "/"}, {"label": "Seguridad"}, {"label": "Programas"}],
    },
    "seguridad/parametros": {
        "title": "Parámetros del sistema",
        "icon_name": "settings",
        "phase": "Fase 1 — Seguridad",
        "desc": "Configuración global de la plataforma.",
        "crumbs": [
            {"label": "Inicio", "url": "/"},
            {"label": "Seguridad"},
            {"label": "Parámetros"},
        ],
    },
    "inventarios/almacenes": {
        "title": "Almacenes",
        "icon_name": "warehouse",
        "phase": "Fase 2 — Inventarios",
        "desc": "Administración de almacenes físicos y virtuales asignados por sucursal.",
        "crumbs": [
            {"label": "Inicio", "url": "/"},
            {"label": "Inventarios"},
            {"label": "Almacenes"},
        ],
    },
    "inventarios/articulos": {
        "title": "Artículos",
        "icon_name": "tag",
        "phase": "Fase 2 — Inventarios",
        "desc": "Catálogo maestro de artículos del sistema.",
        "crumbs": [
            {"label": "Inicio", "url": "/"},
            {"label": "Inventarios"},
            {"label": "Artículos"},
        ],
    },
    "inventarios/movimientos": {
        "title": "Movimientos de inventario",
        "icon_name": "refresh",
        "phase": "Fase 2 — Inventarios",
        "desc": "Entradas, salidas y ajustes de inventario.",
        "crumbs": [
            {"label": "Inicio", "url": "/"},
            {"label": "Inventarios"},
            {"label": "Movimientos"},
        ],
    },
    "inventarios/conteos": {
        "title": "Conteos cíclicos",
        "icon_name": "package",
        "phase": "Fase 2 — Inventarios",
        "desc": "Programación y captura de inventarios físicos por almacén.",
        "crumbs": [{"label": "Inicio", "url": "/"}, {"label": "Inventarios"}, {"label": "Conteos"}],
    },
    "operaciones/dashboard": {
        "title": "Dashboard de operaciones",
        "icon_name": "dashboard",
        "phase": "Fase 3 — Operaciones",
        "desc": "KPIs ejecutivos del flujo de órdenes de trabajo.",
        "crumbs": [
            {"label": "Inicio", "url": "/"},
            {"label": "Operaciones"},
            {"label": "Dashboard OT"},
        ],
    },
    "operaciones/ot": {
        "title": "Órdenes de trabajo",
        "icon_name": "truck",
        "phase": "Fase 3 — Operaciones",
        "desc": "Captura e importación desde PDF de órdenes de trabajo por sucursal.",
        "crumbs": [
            {"label": "Inicio", "url": "/"},
            {"label": "Operaciones"},
            {"label": "Órdenes de trabajo"},
        ],
    },
    "operaciones/seguimiento": {
        "title": "Seguimiento de OT",
        "icon_name": "truck",
        "phase": "Fase 3 — Operaciones",
        "desc": "Seguimiento masivo de partidas con cambio de estatus por lote.",
        "crumbs": [
            {"label": "Inicio", "url": "/"},
            {"label": "Operaciones"},
            {"label": "Seguimiento OT"},
        ],
    },
    "operaciones/fletes": {
        "title": "Órdenes de flete",
        "icon_name": "truck",
        "phase": "Fase 3 — Operaciones",
        "desc": "Asignación de partidas a fletes y embarques.",
        "crumbs": [
            {"label": "Inicio", "url": "/"},
            {"label": "Operaciones"},
            {"label": "Órdenes de flete"},
        ],
    },
    "operaciones/recepcion": {
        "title": "Recepción de mercancía",
        "icon_name": "truck",
        "phase": "Fase 3 — Operaciones",
        "desc": "Recepción contra orden de compra.",
        "crumbs": [
            {"label": "Inicio", "url": "/"},
            {"label": "Operaciones"},
            {"label": "Recepción"},
        ],
    },
    "operaciones/traspasos": {
        "title": "Traspasos entre sucursales",
        "icon_name": "refresh",
        "phase": "Fase 3 — Operaciones",
        "desc": "Movimientos de mercancía entre ubicaciones.",
        "crumbs": [
            {"label": "Inicio", "url": "/"},
            {"label": "Operaciones"},
            {"label": "Traspasos"},
        ],
    },
    "operaciones/mermas": {
        "title": "Mermas",
        "icon_name": "warning",
        "phase": "Fase 3 — Operaciones",
        "desc": "Registro y autorización de mermas.",
        "crumbs": [{"label": "Inicio", "url": "/"}, {"label": "Operaciones"}, {"label": "Mermas"}],
    },
    "reportes": {
        "title": "Reportes operativos",
        "icon_name": "chart",
        "phase": "Fase 4 — Cierre",
        "desc": "Reportes ejecutivos y operativos.",
        "crumbs": [{"label": "Inicio", "url": "/"}, {"label": "Reportes"}],
    },
    "auditoria": {
        "title": "Bitácora de auditoría",
        "icon_name": "shieldCheck",
        "phase": "Fase 4 — Cierre",
        "desc": "Registro completo de acciones del sistema.",
        "crumbs": [{"label": "Inicio", "url": "/"}, {"label": "Auditoría"}],
    },
}


@login_required
def placeholder(request: HttpRequest, route: str) -> HttpResponse:
    """Renderiza una pantalla 'en construcción' para módulos pendientes."""
    config = PLACEHOLDER_SCREENS.get(
        route,
        {
            "title": route,
            "icon_name": "cube",
            "phase": "Fase posterior",
            "desc": "Pantalla pendiente de implementación.",
            "crumbs": [{"label": "Inicio", "url": "/"}, {"label": route}],
        },
    )
    return render(request, "dashboard/placeholder.html", config)
