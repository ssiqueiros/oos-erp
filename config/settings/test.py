"""Configuración para la suite pytest.

Hereda de `dev.py` con dos overrides críticos:

1. **Cache en memoria del proceso pytest** (LocMemCache) en lugar de Redis.
   Aísla cache (y sesiones, porque `SESSION_ENGINE` apunta al cache) del
   Redis de desarrollo.
2. **Email a `locmem`** para que los tests asseren contra `mail.outbox`.

Este archivo solo va en `pyproject.toml` como `DJANGO_SETTINGS_MODULE` para
pytest. El runserver y los management commands siguen usando
`config.settings.dev`.
"""

from .dev import *

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "test-cache",
    }
}

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
