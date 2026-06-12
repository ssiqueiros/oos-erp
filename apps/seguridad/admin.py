from django.contrib import admin

from .models import (
    BitacoraAcceso,
    BitacoraAccion,
    ConfiguracionCorreoUsuario,
    HistorialPassword,
    Menu,
    MenuPrograma,
    Parametro,
    Privilegio,
    PrivilegioPrograma,
    Programa,
    Responsabilidad,
    ResponsabilidadUsuario,
    ResponsabilidadUsuarioPrivilegio,
    SegundoFactor,
    Subprograma,
    UsuarioSucursal,
)

AUDIT_FIELDS = ("fecha_alta", "fecha_modificacion", "creado_por", "modificado_por")


# ---------------------------------------------------------------------------
# Núcleo RBAC
# ---------------------------------------------------------------------------


@admin.register(Responsabilidad)
class ResponsabilidadAdmin(admin.ModelAdmin):
    list_display = ("orden", "nombre", "icono", "activo")
    list_display_links = ("nombre",)
    list_filter = ("activo",)
    search_fields = ("nombre", "descripcion")
    readonly_fields = AUDIT_FIELDS
    ordering = ("orden",)


@admin.register(Programa)
class ProgramaAdmin(admin.ModelAdmin):
    list_display = ("clave", "nombre", "nombre_modulo", "tipo", "url_name", "activo")
    list_display_links = ("clave", "nombre")
    list_filter = ("tipo", "nombre_modulo", "activo")
    search_fields = ("clave", "nombre", "descripcion", "url_name", "nombre_modulo")
    readonly_fields = AUDIT_FIELDS
    ordering = ("clave",)


@admin.register(Subprograma)
class SubprogramaAdmin(admin.ModelAdmin):
    list_display = ("programa_padre", "programa_hijo", "activo")
    list_filter = ("activo",)
    search_fields = (
        "programa_padre__clave",
        "programa_padre__nombre",
        "programa_hijo__clave",
        "programa_hijo__nombre",
    )
    autocomplete_fields = ("programa_padre", "programa_hijo")
    readonly_fields = AUDIT_FIELDS


@admin.register(Menu)
class MenuAdmin(admin.ModelAdmin):
    list_display = ("responsabilidad", "orden", "nombre", "etiqueta", "icono", "activo")
    list_filter = ("responsabilidad", "activo")
    search_fields = ("nombre", "etiqueta")
    autocomplete_fields = ("responsabilidad",)
    readonly_fields = AUDIT_FIELDS
    ordering = ("responsabilidad", "orden")


@admin.register(MenuPrograma)
class MenuProgramaAdmin(admin.ModelAdmin):
    list_display = ("menu", "orden", "programa", "etiqueta", "activo")
    list_filter = ("menu__responsabilidad", "activo")
    search_fields = ("etiqueta", "programa__clave", "programa__nombre")
    autocomplete_fields = ("menu", "programa")
    readonly_fields = AUDIT_FIELDS
    ordering = ("menu", "orden")


@admin.register(Privilegio)
class PrivilegioAdmin(admin.ModelAdmin):
    list_display = ("clave", "nombre", "base", "orden", "activo")
    list_filter = ("base", "activo")
    search_fields = ("clave", "nombre")
    readonly_fields = AUDIT_FIELDS
    ordering = ("-base", "orden", "clave")


@admin.register(PrivilegioPrograma)
class PrivilegioProgramaAdmin(admin.ModelAdmin):
    list_display = ("programa", "privilegio", "activo")
    list_filter = ("privilegio", "activo")
    search_fields = ("programa__clave", "programa__nombre", "privilegio__clave")
    autocomplete_fields = ("programa", "privilegio")
    readonly_fields = AUDIT_FIELDS


# ---------------------------------------------------------------------------
# Asignaciones a usuario
# ---------------------------------------------------------------------------


@admin.register(ResponsabilidadUsuario)
class ResponsabilidadUsuarioAdmin(admin.ModelAdmin):
    list_display = ("usuario", "responsabilidad")
    list_filter = ("responsabilidad",)
    search_fields = (
        "usuario__username",
        "usuario__clave_empleado",
        "responsabilidad__nombre",
    )
    autocomplete_fields = ("usuario", "responsabilidad")
    readonly_fields = AUDIT_FIELDS


@admin.register(ResponsabilidadUsuarioPrivilegio)
class ResponsabilidadUsuarioPrivilegioAdmin(admin.ModelAdmin):
    list_display = ("responsabilidad_usuario", "privilegio_programa")
    search_fields = (
        "responsabilidad_usuario__usuario__username",
        "privilegio_programa__programa__clave",
        "privilegio_programa__privilegio__clave",
    )
    autocomplete_fields = ("responsabilidad_usuario", "privilegio_programa")
    readonly_fields = AUDIT_FIELDS


@admin.register(UsuarioSucursal)
class UsuarioSucursalAdmin(admin.ModelAdmin):
    list_display = ("usuario", "sucursal")
    search_fields = (
        "usuario__username",
        "usuario__clave_empleado",
        "sucursal__codigo",
        "sucursal__nombre",
    )
    autocomplete_fields = ("usuario", "sucursal")
    readonly_fields = AUDIT_FIELDS


@admin.register(ConfiguracionCorreoUsuario)
class ConfiguracionCorreoUsuarioAdmin(admin.ModelAdmin):
    list_display = ("usuario", "email", "verificada", "fecha_ultima_verificacion", "activo")
    list_filter = ("verificada", "activo")
    search_fields = ("usuario__username", "email")
    autocomplete_fields = ("usuario",)
    readonly_fields = (
        "password_cifrado",
        "fecha_ultima_verificacion",
    ) + AUDIT_FIELDS
    fieldsets = (
        ("Usuario y correo", {"fields": ("usuario", "email", "activo")}),
        (
            "Estado",
            {"fields": ("verificada", "fecha_ultima_verificacion", "password_cifrado")},
        ),
        ("Auditoría", {"fields": AUDIT_FIELDS, "classes": ("collapse",)}),
    )


# ---------------------------------------------------------------------------
# Parámetros globales
# ---------------------------------------------------------------------------


@admin.register(Parametro)
class ParametroAdmin(admin.ModelAdmin):
    list_display = ("clave", "valor", "tipo_dato", "categoria", "activo")
    list_display_links = ("clave",)
    list_filter = ("categoria", "tipo_dato", "activo")
    search_fields = ("clave", "nombre", "descripcion")
    readonly_fields = AUDIT_FIELDS
    ordering = ("categoria", "clave")


# ---------------------------------------------------------------------------
# Auditoría y seguridad operativa — todas read-only
# ---------------------------------------------------------------------------


class ReadOnlyAdmin(admin.ModelAdmin):
    """Base para tablas de log: no se pueden modificar/crear/eliminar desde admin."""

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(BitacoraAcceso)
class BitacoraAccesoAdmin(ReadOnlyAdmin):
    list_display = ("fecha_hora", "tipo", "username_intentado", "usuario", "ip")
    list_filter = ("tipo",)
    search_fields = ("username_intentado", "usuario__username", "ip", "session_key", "motivo")
    date_hierarchy = "fecha_hora"
    ordering = ("-fecha_hora",)


@admin.register(BitacoraAccion)
class BitacoraAccionAdmin(ReadOnlyAdmin):
    list_display = (
        "fecha_hora",
        "usuario",
        "accion",
        "programa",
        "tabla_afectada",
        "registro_id",
    )
    list_filter = ("accion", "programa")
    search_fields = (
        "usuario__username",
        "programa__clave",
        "tabla_afectada",
        "session_key",
        "descripcion",
    )
    date_hierarchy = "fecha_hora"
    ordering = ("-fecha_hora",)


@admin.register(HistorialPassword)
class HistorialPasswordAdmin(ReadOnlyAdmin):
    list_display = ("usuario", "motivo_cambio", "fecha_cambio")
    list_filter = ("motivo_cambio",)
    search_fields = ("usuario__username", "usuario__clave_empleado")
    date_hierarchy = "fecha_cambio"
    ordering = ("-fecha_cambio",)

    exclude = ("password_hash",)


@admin.register(SegundoFactor)
class SegundoFactorAdmin(admin.ModelAdmin):
    list_display = (
        "usuario",
        "tipo",
        "activo",
        "fecha_activacion",
        "contador_fallidos",
        "bloqueado_hasta",
    )
    list_filter = ("tipo", "activo")
    search_fields = ("usuario__username", "usuario__clave_empleado")
    autocomplete_fields = ("usuario",)
    readonly_fields = (
        "secret_cifrado",
        "codigos_backup",
        "fecha_activacion",
        "ultima_verificacion_exitosa",
        "ultima_verificacion_fallida",
        "contador_fallidos",
    ) + AUDIT_FIELDS
    fieldsets = (
        ("Usuario", {"fields": ("usuario", "tipo", "activo")}),
        (
            "Tracking",
            {
                "fields": (
                    "fecha_activacion",
                    "ultima_verificacion_exitosa",
                    "ultima_verificacion_fallida",
                    "contador_fallidos",
                    "bloqueado_hasta",
                )
            },
        ),
        (
            "Sensibles",
            {"fields": ("secret_cifrado", "codigos_backup"), "classes": ("collapse",)},
        ),
        ("Auditoría", {"fields": AUDIT_FIELDS, "classes": ("collapse",)}),
    )

    def has_add_permission(self, request) -> bool:
        return False
