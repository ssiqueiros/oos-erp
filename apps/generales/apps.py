from django.apps import AppConfig


class GeneralesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.generales"
    verbose_name = "Catálogos generales"

    def ready(self) -> None:
        from apps.generales import signals  # noqa: F401
