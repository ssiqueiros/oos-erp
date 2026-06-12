"""Iconos line-style (Lucide/Phosphor) inline como SVG.

Uso en templates:
    {% load oos_icons %}
    {% icon "dashboard" %}
    {% icon "shield" size=20 %}
    {% icon "bell" extra_class="topbar__btn-icon" %}
"""

from django import template
from django.utils.safestring import SafeString, mark_safe

register = template.Library()

ICON_PATHS: dict[str, str] = {
    "dashboard": (
        '<rect x="3" y="3" width="7" height="9" rx="1.5"/>'
        '<rect x="14" y="3" width="7" height="5" rx="1.5"/>'
        '<rect x="14" y="12" width="7" height="9" rx="1.5"/>'
        '<rect x="3" y="16" width="7" height="5" rx="1.5"/>'
    ),
    "shield": '<path d="M12 3 4 6v6c0 4.5 3.2 7.8 8 9 4.8-1.2 8-4.5 8-9V6l-8-3Z"/>',
    "shieldCheck": (
        '<path d="M12 3 4 6v6c0 4.5 3.2 7.8 8 9 4.8-1.2 8-4.5 8-9V6l-8-3Z"/>'
        '<path d="m9 12 2 2 4-4"/>'
    ),
    "warehouse": (
        '<path d="M3 9.5 12 4l9 5.5V20H3V9.5Z"/>' '<path d="M7 20v-7h10v7M7 15h10M7 18h10"/>'
    ),
    "truck": (
        '<rect x="2" y="6" width="11" height="10" rx="1.5"/>'
        '<path d="M13 9h4l4 4v3h-3"/>'
        '<circle cx="7" cy="18" r="2"/>'
        '<circle cx="17" cy="18" r="2"/>'
    ),
    "chart": '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
    "cube": (
        '<path d="M12 3 3 7.5v9L12 21l9-4.5v-9L12 3Z"/>' '<path d="M3 7.5 12 12l9-4.5M12 12v9"/>'
    ),
    "package": (
        '<path d="M3 7.5 12 3l9 4.5v9L12 21 3 16.5v-9Z"/>'
        '<path d="M3 7.5 12 12l9-4.5M12 12v9M7.5 5.2l9 4.6"/>'
    ),
    "tag": ('<path d="M20 12 12 4H4v8l8 8 8-8Z"/>' '<circle cx="8" cy="8" r="1.4"/>'),
    "refresh": (
        '<path d="M4 12a8 8 0 0 1 13.7-5.7L21 9m0-5v5h-5"/>'
        '<path d="M20 12a8 8 0 0 1-13.7 5.7L3 15m0 5v-5h5"/>'
    ),
    "settings": (
        '<circle cx="12" cy="12" r="3"/>'
        '<path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3'
        " 1.7 1.7 0 0 0-1 1.5V21a2 2 0 0 1-4 0v-.1A1.7 1.7 0 0 0 9 19.4a1.7 1.7 0 0 0-1.8.3l-.1.1"
        "a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 0 1 0-4h.1"
        "A1.7 1.7 0 0 0 4.6 9a1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3"
        "H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 0 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1"
        "a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9c.4.6 1 1 1.5 1H21a2 2 0 0 1 0 4h-.1"
        'a1.7 1.7 0 0 0-1.5 1Z"/>'
    ),
    "warning": ('<path d="M12 3 2 21h20L12 3Z"/>' '<path d="M12 10v5M12 18v.5"/>'),
    "bell": (
        '<path d="M5 17h14a1 1 0 0 0 .8-1.6L18 13V9a6 6 0 1 0-12 0v4l-1.8 2.4A1 1 0 0 0 5 17Z"/>'
        '<path d="M10 20a2 2 0 0 0 4 0"/>'
    ),
    "search": '<circle cx="11" cy="11" r="7"/><path d="m16 16 5 5"/>',
    "moon": '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z"/>',
    "sun": (
        '<circle cx="12" cy="12" r="4"/>'
        '<path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'
    ),
    "menu": '<path d="M3 6h18M3 12h18M3 18h18"/>',
    "chevronRight": '<path d="m9 6 6 6-6 6"/>',
    "chevronLeft": '<path d="m15 6-6 6 6 6"/>',
    "chevronDown": '<path d="m6 9 6 6 6-6"/>',
    "logout": '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>',
    "expand": '<path d="M3 8V4h4M21 8V4h-4M3 16v4h4M21 16v4h-4"/>',
    "x": '<path d="m6 6 12 12M18 6 6 18"/>',
    "sliders": (
        '<path d="M4 6h10M18 6h2M4 12h2M10 12h10M4 18h12M20 18h0"/>'
        '<circle cx="16" cy="6" r="2"/><circle cx="8" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>'
    ),
    "folder": (
        '<path d="M22 19V8a2 2 0 0 0-2-2h-8.5L9 4H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2Z"/>'
    ),
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "edit": (
        '<path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/>'
        '<path d="m18.5 2.5 3 3L12 16l-4 1 1-4 9.5-9.5Z"/>'
    ),
    "trash": (
        '<path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/>'
        '<path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>'
    ),
    "download": (
        '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>' '<path d="M7 10l5 5 5-5M12 15V3"/>'
    ),
    "upload": (
        '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>' '<path d="M17 8l-5-5-5 5M12 3v12"/>'
    ),
    "mail": ('<rect x="3" y="5" width="18" height="14" rx="2"/>' '<path d="m3 7 9 6 9-6"/>'),
    "phone": (
        '<path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6'
        " 19.8 19.8 0 0 1-3.1-8.7A2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1.9.3 1.8.6 2.7"
        " a2 2 0 0 1-.5 2.1L7.9 9.7a16 16 0 0 0 6 6l1.2-1.2a2 2 0 0 1 2.1-.5c.9.3 1.8.5"
        ' 2.7.6a2 2 0 0 1 1.7 2Z"/>'
    ),
    "user": (
        '<path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/>' '<circle cx="12" cy="7" r="4"/>'
    ),
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "info": ('<circle cx="12" cy="12" r="9"/>' '<path d="M12 16v-4M12 8h.01"/>'),
    "key": (
        '<circle cx="7.5" cy="15.5" r="4.5"/>' '<path d="m10.7 12.3 9.1-9.1M16 8l3 3M14 10l3 3"/>'
    ),
    "more": (
        '<circle cx="5" cy="12" r="1.5"/>'
        '<circle cx="12" cy="12" r="1.5"/>'
        '<circle cx="19" cy="12" r="1.5"/>'
    ),
    "circle": '<circle cx="12" cy="12" r="9"/>',
    "users": (
        '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/>'
        '<circle cx="9" cy="7" r="4"/>'
        '<path d="M22 21v-2a4 4 0 0 0-3-3.87"/>'
        '<path d="M16 3.13a4 4 0 0 1 0 7.75"/>'
    ),
    "zap": '<path d="M13 2 4 14h7l-1 8 9-12h-7l1-8Z"/>',
    "arrowUp": '<path d="M12 19V5M5 12l7-7 7 7"/>',
    "arrowDown": '<path d="M12 5v14M19 12l-7 7-7-7"/>',
    "calendar": (
        '<rect x="3" y="5" width="18" height="16" rx="2"/>' '<path d="M16 3v4M8 3v4M3 11h18"/>'
    ),
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
}


@register.simple_tag
def icon(name: str, size: int = 18, extra_class: str = "") -> SafeString:
    """Renderiza un icono SVG inline por nombre."""
    path = ICON_PATHS.get(name)
    if not path:
        return mark_safe(f"<!-- icon not found: {name} -->")  # noqa: S308
    cls = f' class="{extra_class}"' if extra_class else ""
    return mark_safe(  # noqa: S308
        f'<svg{cls} width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
        f'stroke="currentColor" stroke-width="1.6" stroke-linecap="round" '
        f'stroke-linejoin="round" aria-hidden="true">{path}</svg>'
    )


@register.simple_tag
def user_hue(value: str | None) -> int:
    """Hue determinístico 0-5 desde un string (típicamente username).

    Mismo algoritmo que `hueFromString` en JS (DJB-style hash mod 6) para que
    el chip del sidebar/topbar y el chip del grid de Usuarios pinten el mismo
    color para el mismo usuario.
    """
    s = str(value or "")
    h = 0
    for ch in s:
        h = ((h << 5) - h + ord(ch)) & 0xFFFFFFFF
        # Convertir a int32 con signo para igualar el `|0` de JS
        if h >= 0x80000000:
            h -= 0x100000000
    return abs(h) % 6
