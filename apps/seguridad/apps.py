from django.apps import AppConfig


class SeguridadConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.seguridad"
    verbose_name = "Seguridad y permisos"

    def ready(self) -> None:
        from apps.seguridad.auditoria import registrar_signals
        from apps.seguridad.signals import registrar_signals_autenticacion

        registrar_signals()
        registrar_signals_autenticacion()
