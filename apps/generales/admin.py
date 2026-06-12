from django.contrib import admin

from .models import Empresa, Estado, Municipio, Pais, Sucursal

AUDIT_FIELDS = ("fecha_alta", "fecha_modificacion", "creado_por", "modificado_por")

DOMICILIO_FIELDS = (
    "calle",
    "numero_ext",
    "numero_int",
    "colonia",
    "codigo_postal",
    "telefono",
    "pais",
    "estado",
    "municipio",
)


@admin.register(Pais)
class PaisAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nombre", "activo", "fecha_modificacion")
    list_filter = ("activo",)
    search_fields = ("codigo", "nombre")
    readonly_fields = AUDIT_FIELDS
    ordering = ("nombre",)


@admin.register(Estado)
class EstadoAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nombre", "pais", "activo")
    list_filter = ("pais", "activo")
    search_fields = ("codigo", "nombre")
    readonly_fields = AUDIT_FIELDS
    ordering = ("pais", "nombre")
    autocomplete_fields = ("pais",)


@admin.register(Municipio)
class MunicipioAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nombre", "estado", "activo")
    list_filter = ("estado__pais", "estado", "activo")
    search_fields = ("codigo", "nombre", "estado__nombre")
    readonly_fields = AUDIT_FIELDS
    ordering = ("estado", "nombre")
    autocomplete_fields = ("estado",)


@admin.register(Empresa)
class EmpresaAdmin(admin.ModelAdmin):
    list_display = ("clave", "razon_social", "rfc", "activo", "fecha_modificacion")
    list_display_links = ("clave", "razon_social")
    list_filter = ("activo",)
    search_fields = ("clave", "razon_social", "nombre_comercial", "rfc")
    readonly_fields = AUDIT_FIELDS
    autocomplete_fields = ("pais", "estado", "municipio")
    ordering = ("clave",)
    fieldsets = (
        ("Identificación", {"fields": ("clave", "razon_social", "nombre_comercial", "rfc")}),
        ("Contacto", {"fields": ("email", "localidad")}),
        ("Domicilio", {"fields": DOMICILIO_FIELDS}),
        ("Operativo", {"fields": ("activo",)}),
        ("Auditoría", {"fields": AUDIT_FIELDS, "classes": ("collapse",)}),
    )


@admin.register(Sucursal)
class SucursalAdmin(admin.ModelAdmin):
    list_display = ("clave", "nombre", "empresa", "activo", "fecha_modificacion")
    list_display_links = ("clave", "nombre")
    list_filter = ("empresa", "activo")
    search_fields = ("clave", "nombre", "empresa__clave", "empresa__razon_social")
    readonly_fields = AUDIT_FIELDS
    autocomplete_fields = ("empresa", "pais", "estado", "municipio")
    ordering = ("empresa", "clave")
    fieldsets = (
        ("Identificación", {"fields": ("empresa", "clave", "nombre")}),
        ("Domicilio", {"fields": DOMICILIO_FIELDS}),
        ("Observaciones", {"fields": ("observaciones",)}),
        ("Operativo", {"fields": ("activo",)}),
        ("Auditoría", {"fields": AUDIT_FIELDS, "classes": ("collapse",)}),
    )
