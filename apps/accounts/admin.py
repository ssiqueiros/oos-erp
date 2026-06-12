from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import TipoUsuario, Usuario


@admin.register(TipoUsuario)
class TipoUsuarioAdmin(admin.ModelAdmin):
    list_display = ("clave", "nombre", "dias_caducidad_password", "activo")
    list_filter = ("activo",)
    search_fields = ("clave", "nombre")
    ordering = ("clave",)
    readonly_fields = ("fecha_alta", "fecha_modificacion")


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = (
        "username",
        "clave_empleado",
        "tipo_usuario",
        "email",
        "first_name",
        "last_name",
        "is_active",
        "is_staff",
    )
    list_display_links = ("username", "clave_empleado")
    list_filter = ("is_active", "is_staff", "is_superuser", "tipo_usuario", "empresa", "groups")
    search_fields = ("clave_empleado", "username", "first_name", "last_name", "email")
    ordering = ("username",)
    fieldsets = tuple(UserAdmin.fieldsets or ()) + (
        (
            "OOS",
            {
                "fields": (
                    "clave_empleado",
                    "tipo_usuario",
                    "empresa",
                    "celular",
                    "foto",
                    "estado",
                    "intentos_fallidos",
                    "bloqueado_hasta",
                    "fecha_ultimo_cambio_password",
                    "fecha_link_activacion",
                    "link_activacion_expira",
                )
            },
        ),
    )
    add_fieldsets = tuple(UserAdmin.add_fieldsets or ()) + (
        ("OOS", {"fields": ("clave_empleado", "tipo_usuario", "estado")}),
    )
    readonly_fields = ("fecha_alta", "fecha_modificacion")
