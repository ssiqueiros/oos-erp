"""Configuración para desarrollo local (PostgreSQL y Redis en Docker Compose)."""

from .base import *

DEBUG = True
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "0.0.0.0", "web"]

# Correos a archivo: cada envío queda en BASE_DIR/tmp/emails/<timestamp>.log,
# legible desde VSCode. Carpeta gitignored.
EMAIL_BACKEND = "django.core.mail.backends.filebased.EmailBackend"
EMAIL_FILE_PATH = BASE_DIR / "tmp" / "emails"

INTERNAL_IPS = ["127.0.0.1"]

CORS_ALLOW_ALL_ORIGINS = True

COMPRESS_ENABLED = False
