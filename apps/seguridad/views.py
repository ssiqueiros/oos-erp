from typing import cast

from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from apps.seguridad.decorators import require_privilegio
from apps.seguridad.models import (
    BitacoraAcceso,
    BitacoraAccion,
    Menu,
    Parametro,
    Privilegio,
    Programa,
    Responsabilidad,
)
from apps.seguridad.utils import resolver_responsabilidad_activa

MESES_ES = [
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
]
DIAS_ES = [
    "lunes",
    "martes",
    "miércoles",
    "jueves",
    "viernes",
    "sábado",
    "domingo",
]


def _saludo_y_fecha(now_local):
    """Devuelve (saludo, fecha_completa_es_mx) según la hora local.

    El locale es-MX del servidor no es confiable cross-platform (Linux/Windows
    cargan distintas tablas), por eso formateamos a mano.
    """
    hour = now_local.hour
    if hour < 12:
        saludo = "Buenos días"
    elif hour < 19:
        saludo = "Buenas tardes"
    else:
        saludo = "Buenas noches"
    dia_semana = DIAS_ES[now_local.weekday()]
    mes = MESES_ES[now_local.month - 1]
    fecha = f"{dia_semana}, {now_local.day} de {mes} de {now_local.year}"
    return saludo, fecha


def _get_programa(clave: str) -> Programa | None:
    """Devuelve el Programa con la clave dada o None si no existe en BD todavía."""
    return Programa.objects.filter(clave=clave, activo=True).first()


def _privilegios_usuario(request, programa_clave: str) -> list[str]:
    """Lista de claves de privilegios del usuario para el programa en la Responsabilidad activa."""
    responsabilidad = resolver_responsabilidad_activa(request, programa_clave)
    cache = getattr(request, "privilegios", None)
    if cache is None:
        return []
    return cast(list[str], cache.get(programa_clave, responsabilidad))


def _campos_meta(modelo) -> dict:
    """Metadata útil de cada campo del modelo (verbose_name, help_text, max_length)."""
    meta = {}
    for f in modelo._meta.get_fields():
        if not getattr(f, "concrete", False):
            continue
        if f.name in {"id", "fecha_alta", "fecha_modificacion", "creado_por", "modificado_por"}:
            continue
        meta[f.name] = {
            "verbose_name": str(getattr(f, "verbose_name", "") or ""),
            "help_text": str(getattr(f, "help_text", "") or ""),
            "max_length": getattr(f, "max_length", None),
        }
    return meta


# ---------------------------------------------------------------------------
# Dashboard del módulo Seguridad (épica 1.24)
# ---------------------------------------------------------------------------


@require_privilegio("SEG_DASHBOARD_LIST", "CONS")
def dashboard_seguridad(request):
    """Pantalla resumen del módulo Seguridad.

    Renderiza el shell HTML con greeting + fecha server-side. Los KPIs,
    charts y listas los carga el JS consumiendo
    /api/seguridad/dashboard-seguridad/resumen/ (un solo request agregado).
    """
    programa = _get_programa("SEG_DASHBOARD_LIST")
    privilegios = _privilegios_usuario(request, "SEG_DASHBOARD_LIST")
    now_local = timezone.localtime()
    saludo, fecha_completa = _saludo_y_fecha(now_local)
    nombre_corto = (request.user.first_name or request.user.username).split(" ")[0]
    return render(
        request,
        "seguridad/dashboard/index.html",
        {
            "crumbs": [
                {"label": "Seguridad", "url": None},
                {"label": programa.nombre if programa else "Dashboard", "url": None},
            ],
            "programa": programa,
            "privilegios": privilegios,
            "saludo": saludo,
            "fecha_completa": fecha_completa,
            "nombre_corto": nombre_corto,
        },
    )


# ---------------------------------------------------------------------------
# Parámetros del sistema (CRUD estándar — épica 1.36-A: CRUD plano)
# ---------------------------------------------------------------------------


@require_privilegio("SEG_PARAMETROS_LIST", "CONS")
def parametros_list(request):
    """Listado de parámetros del sistema."""
    programa = _get_programa("SEG_PARAMETROS_LIST")
    privilegios = _privilegios_usuario(request, "SEG_PARAMETROS_LIST")
    return render(
        request,
        "seguridad/parametros/list.html",
        {
            "crumbs": [
                {"label": "Seguridad", "url": None},
                {"label": programa.nombre if programa else "Parámetros del sistema", "url": None},
            ],
            "programa": programa,
            "privilegios": privilegios,
            "campos_meta": _campos_meta(Parametro),
        },
    )


# ---------------------------------------------------------------------------
# Privilegios (CRUD estándar — épica 1.28)
# ---------------------------------------------------------------------------


@require_privilegio("SEG_PRIVILEGIOS_LIST", "CONS")
def privilegios_list(request):
    """Listado de privilegios.

    Renderiza el shell HTML. Los datos los carga el JS de la pantalla
    consumiendo /api/seguridad/privilegios/.
    """
    programa = _get_programa("SEG_PRIVILEGIOS_LIST")
    privilegios = _privilegios_usuario(request, "SEG_PRIVILEGIOS_LIST")
    return render(
        request,
        "seguridad/privilegios/list.html",
        {
            "crumbs": [
                {"label": "Seguridad", "url": None},
                {"label": programa.nombre if programa else "Privilegios", "url": None},
            ],
            "programa": programa,
            "privilegios": privilegios,
            "campos_meta": _campos_meta(Privilegio),
        },
    )


# ---------------------------------------------------------------------------
# Centro de comando de Responsabilidades — Vista A (épica 1.9)
# ---------------------------------------------------------------------------


@require_privilegio("SEG_RESPONSABILIDAD_LIST", "CONS")
def responsabilidades_list(request):
    """Listado de responsabilidades (Vista A del centro de comando).

    Renderiza el shell HTML. Los datos los carga el JS de la pantalla
    consumiendo /api/seguridad/responsabilidades/. Las vistas B (matriz de
    privilegios) y C (editor de menús) se entregan en hitos posteriores y
    se navegan desde esta lista.
    """
    programa = _get_programa("SEG_RESPONSABILIDAD_LIST")
    privilegios = _privilegios_usuario(request, "SEG_RESPONSABILIDAD_LIST")
    return render(
        request,
        "seguridad/responsabilidades/list.html",
        {
            "crumbs": [
                {"label": "Seguridad", "url": None},
                {"label": programa.nombre if programa else "Responsabilidades", "url": None},
            ],
            "programa": programa,
            "privilegios": privilegios,
            "campos_meta": _campos_meta(Responsabilidad),
        },
    )


@require_privilegio("SEG_RESPONSABILIDAD_LIST", "CONS")
def responsabilidad_menus(request, resp_id: int):
    """Editor de menús de una Responsabilidad (Vista C del centro de comando).

    Renderiza el shell HTML con layout split (aside izq: lista de Menús; sección
    der: tabla de Programas asignados al Menú seleccionado con reorden inline).
    Los datos los carga el JS consumiendo /api/seguridad/menus/?responsabilidad=<id>
    y /api/seguridad/menu-programas/?menu=<id>.
    """
    responsabilidad = get_object_or_404(Responsabilidad, pk=resp_id)
    programa = _get_programa("SEG_RESPONSABILIDAD_LIST")
    privilegios = _privilegios_usuario(request, "SEG_RESPONSABILIDAD_LIST")
    return render(
        request,
        "seguridad/responsabilidades/menus.html",
        {
            "crumbs": [
                {"label": "Seguridad", "url": None},
                {
                    "label": programa.nombre if programa else "Responsabilidades",
                    "url": "/seguridad/responsabilidades/",
                },
                {"label": responsabilidad.nombre, "url": None},
                {"label": "Menús", "url": None},
            ],
            "responsabilidad": responsabilidad,
            "programa": programa,
            "privilegios": privilegios,
            "campos_meta_menu": _campos_meta(Menu),
        },
    )


@require_privilegio("SEG_ACCESOS_USUARIO_LIST", "CONS")
def accesos_usuario_list(request):
    """Reporte consolidado de accesos por usuario — épica 1.42.

    Renderiza el shell HTML con layout split: aside izq lista de usuarios
    (con buscador y filtro de estado), sección derecha árbol read-only de
    responsabilidades → menús → programas → privilegios del usuario
    seleccionado. Los datos los carga el JS consumiendo
    /api/accounts/usuarios/ y /api/seguridad/accesos-usuario/<id>/.
    """
    programa = _get_programa("SEG_ACCESOS_USUARIO_LIST")
    privilegios = _privilegios_usuario(request, "SEG_ACCESOS_USUARIO_LIST")
    return render(
        request,
        "seguridad/accesos_usuario/list.html",
        {
            "crumbs": [
                {"label": "Seguridad", "url": None},
                {"label": programa.nombre if programa else "Accesos del usuario", "url": None},
            ],
            "programa": programa,
            "privilegios": privilegios,
        },
    )


@require_privilegio("SEG_RESPONSABILIDAD_LIST", "CONS")
def responsabilidad_centro_comando(request, resp_id: int):
    """Centro de comando de una Responsabilidad — Vista B (épica 1.9).

    Renderiza el shell HTML con layout split: aside izq lista de usuarios
    asignados, sección derecha matriz Programa x Privilegio del usuario
    seleccionado (agrupada por Menú). Los datos los carga el JS consumiendo
    /api/seguridad/responsabilidades/<id>/matriz-estructura/ y
    /api/seguridad/responsabilidad-usuarios/?responsabilidad=<id>.
    """
    responsabilidad = get_object_or_404(Responsabilidad, pk=resp_id)
    programa = _get_programa("SEG_RESPONSABILIDAD_LIST")
    privilegios = _privilegios_usuario(request, "SEG_RESPONSABILIDAD_LIST")
    return render(
        request,
        "seguridad/responsabilidades/centro_comando.html",
        {
            "crumbs": [
                {"label": "Seguridad", "url": None},
                {
                    "label": programa.nombre if programa else "Responsabilidades",
                    "url": "/seguridad/responsabilidades/",
                },
                {"label": responsabilidad.nombre, "url": None},
                {"label": "Privilegios", "url": None},
            ],
            "responsabilidad": responsabilidad,
            "programa": programa,
            "privilegios": privilegios,
        },
    )


# ---------------------------------------------------------------------------
# Programas (CRUD + tabs Privilegios y Subprogramas — épica 1.27)
# ---------------------------------------------------------------------------


@require_privilegio("SEG_PROGRAMAS_LIST", "CONS")
def programa_list(request):
    """Listado de programas / subprogramas / funciones del sistema.

    Renderiza el shell HTML con slide panel de 3 tabs (Datos / Privilegios /
    Subprogramas). Los datos los carga el JS consumiendo /api/seguridad/programas/.
    """
    programa = _get_programa("SEG_PROGRAMAS_LIST")
    privilegios = _privilegios_usuario(request, "SEG_PROGRAMAS_LIST")
    aplicaciones = list(
        Programa.objects.exclude(nombre_modulo="")
        .values_list("nombre_modulo", flat=True)
        .distinct()
        .order_by("nombre_modulo")
    )
    return render(
        request,
        "seguridad/programas/list.html",
        {
            "crumbs": [
                {"label": "Seguridad", "url": None},
                {"label": programa.nombre if programa else "Programas", "url": None},
            ],
            "programa": programa,
            "privilegios": privilegios,
            "campos_meta": _campos_meta(Programa),
            "tipos_programa": [
                {"value": Programa.Tipo.PROGRAMA, "label": "Programa"},
                {"value": Programa.Tipo.SUBPROGRAMA, "label": "Subprograma"},
                {"value": Programa.Tipo.FUNCION, "label": "Función"},
            ],
            "aplicaciones_existentes": aplicaciones,
        },
    )


# ---------------------------------------------------------------------------
# Bitácora de Acceso (viewer read-only — épica 1.38)
# ---------------------------------------------------------------------------


@require_privilegio("SEG_BITACORA_ACCESO_LIST", "CONS")
def bitacora_acceso_list(request):
    """Viewer read-only de eventos de autenticación.

    Renderiza el shell HTML. Los datos los carga el JS consumiendo
    /api/seguridad/bitacora-acceso/ con filtros de rango de fecha,
    tipo, usuario e IP.
    """
    programa = _get_programa("SEG_BITACORA_ACCESO_LIST")
    privilegios = _privilegios_usuario(request, "SEG_BITACORA_ACCESO_LIST")
    tipos = [{"value": k, "label": v} for k, v in BitacoraAcceso.Tipo.choices]
    return render(
        request,
        "seguridad/bitacora_acceso/list.html",
        {
            "crumbs": [
                {"label": "Seguridad", "url": None},
                {"label": programa.nombre if programa else "Bitácora de acceso", "url": None},
            ],
            "programa": programa,
            "privilegios": privilegios,
            "tipos_acceso": tipos,
        },
    )


# ---------------------------------------------------------------------------
# Bitácora de Acción (viewer read-only — épica 1.39)
# ---------------------------------------------------------------------------


@require_privilegio("SEG_BITACORA_ACCION_LIST", "CONS")
def bitacora_accion_list(request):
    """Viewer read-only de acciones operativas con diff JSON.

    Renderiza el shell HTML con slideover lateral para el detalle del diff.
    Los datos de lista vienen de /api/seguridad/bitacora-accion/ y el
    detalle (con `datos_antes` y `datos_despues`) de
    /api/seguridad/bitacora-accion/<id>/.
    """
    programa = _get_programa("SEG_BITACORA_ACCION_LIST")
    privilegios = _privilegios_usuario(request, "SEG_BITACORA_ACCION_LIST")
    # EXPORT se omite del combo: por el momento los exports no se registran
    # porque la mayoría son client-side (Smart.UI Grid exportData) y los
    # server-side (1.42) no instrumentan log_accion. Pendiente fix transversal.
    acciones = [
        {"value": k, "label": v}
        for k, v in BitacoraAccion.Accion.choices
        if k != BitacoraAccion.Accion.EXPORT
    ]
    return render(
        request,
        "seguridad/bitacora_accion/list.html",
        {
            "crumbs": [
                {"label": "Seguridad", "url": None},
                {"label": programa.nombre if programa else "Bitácora de acción", "url": None},
            ],
            "programa": programa,
            "privilegios": privilegios,
            "acciones": acciones,
        },
    )
