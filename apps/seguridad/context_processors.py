"""Arma el árbol del menú lateral según los privilegios del usuario actual."""

from django.db.models import Prefetch
from django.urls import NoReverseMatch, reverse

from apps.seguridad.models import (
    Menu,
    MenuPrograma,
    Programa,
    Responsabilidad,
    ResponsabilidadUsuario,
    ResponsabilidadUsuarioPrivilegio,
)


def _is_active(request_path, programa_url):
    """True si la URL actual es el Programa o cualquier sub-ruta suya.

    Mantiene el item del sidebar resaltado mientras el usuario navega a
    pantallas hijas (ej. `/seguridad/responsabilidades/4/menus/` debe seguir
    marcando "Responsabilidades" como activo).
    """
    if not request_path or not programa_url:
        return False
    if request_path == programa_url:
        return True
    base = programa_url if programa_url.endswith("/") else programa_url + "/"
    return request_path.startswith(base)


def _arbol_desde_queryset(responsabilidades, *, request_path=""):
    arbol = []
    for resp in responsabilidades:
        menus = []
        for menu in resp.menus.all():
            programas = []
            for menu_prog in menu.programas.all():
                try:
                    url = reverse(menu_prog.programa.url_name)
                except NoReverseMatch:
                    continue
                programas.append(
                    {
                        "etiqueta": menu_prog.etiqueta,
                        "url": url,
                        "view_name": menu_prog.programa.url_name,
                        "orden": menu_prog.orden,
                        "is_active": _is_active(request_path, url),
                    }
                )
            if programas:
                menus.append(
                    {
                        "etiqueta": menu.etiqueta,
                        "icono": menu.icono,
                        "orden": menu.orden,
                        "programas": programas,
                    }
                )
        if menus:
            arbol.append(
                {
                    "nombre": resp.nombre,
                    "icono": resp.icono,
                    "orden": resp.orden,
                    "menus": menus,
                }
            )
    return arbol


def menu_dinamico(request):
    """Construye `menu_dinamico` con la jerarquía Responsabilidad → Menu → Programa.

    Reglas:
      - Anónimo: lista vacía.
      - Superuser: ve todas las Responsabilidades, Menus y Programas activos,
        sin filtrado por privilegios.
      - Usuario normal: solo Responsabilidades asignadas (vía
        ResponsabilidadUsuario) y, dentro, solo Programas donde tiene al menos
        el privilegio CONS.

    Programas que no se incluyen nunca:
      - `activo=False`, `tipo != PROGRAMA`, o `url_name` que no resuelve con
        `reverse()` (pantalla aún no implementada).

    Menus vacíos y Responsabilidades sin menús se omiten para no dejar
    secciones huérfanas en el sidebar.
    """
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {"menu_dinamico": []}

    base_mp_qs = (
        MenuPrograma.objects.filter(
            activo=True,
            programa__activo=True,
            programa__tipo=Programa.Tipo.PROGRAMA,
        )
        .select_related("programa")
        .order_by("orden")
    )

    if user.is_superuser:
        resp_qs = Responsabilidad.objects.filter(activo=True)
    else:
        resp_ids = ResponsabilidadUsuario.objects.filter(usuario=user).values_list(
            "responsabilidad_id", flat=True
        )
        programa_ids_con_cons = ResponsabilidadUsuarioPrivilegio.objects.filter(
            responsabilidad_usuario__usuario=user,
            privilegio_programa__privilegio__clave="CONS",
        ).values_list("privilegio_programa__programa_id", flat=True)

        resp_qs = Responsabilidad.objects.filter(activo=True, id__in=resp_ids)
        base_mp_qs = base_mp_qs.filter(programa_id__in=programa_ids_con_cons)

    qs = resp_qs.prefetch_related(
        Prefetch(
            "menus",
            queryset=Menu.objects.filter(activo=True)
            .order_by("orden")
            .prefetch_related(Prefetch("programas", queryset=base_mp_qs)),
        )
    ).order_by("orden")

    request_path = getattr(request, "path", "") or ""
    return {"menu_dinamico": _arbol_desde_queryset(qs, request_path=request_path)}
