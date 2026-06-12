from django.db import models

from apps.generales.abstracts import AuditableModel


class Pais(AuditableModel):
    codigo = models.CharField(
        max_length=3,
        unique=True,
        verbose_name="código",
        help_text="ISO 3166-1 alpha-3 (ej. MEX)",
    )
    nombre = models.CharField(max_length=120, verbose_name="nombre")
    activo = models.BooleanField(default=True, verbose_name="activo")

    class Meta:
        verbose_name = "país"
        verbose_name_plural = "países"
        ordering = ["nombre"]

    def __str__(self) -> str:
        return f"{self.codigo} — {self.nombre}"


class Estado(AuditableModel):
    pais = models.ForeignKey(
        Pais,
        on_delete=models.PROTECT,
        related_name="estados",
        verbose_name="país",
    )
    codigo = models.CharField(
        max_length=5,
        verbose_name="código",
        help_text="Ej. NL, JAL, CDMX",
    )
    nombre = models.CharField(max_length=120, verbose_name="nombre")
    activo = models.BooleanField(default=True, verbose_name="activo")

    class Meta:
        verbose_name = "estado"
        verbose_name_plural = "estados"
        ordering = ["pais", "nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["pais", "codigo"],
                name="generales_estado_pais_codigo_unique",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.codigo} — {self.nombre}"


class Municipio(AuditableModel):
    estado = models.ForeignKey(
        Estado,
        on_delete=models.PROTECT,
        related_name="municipios",
        verbose_name="estado",
    )
    codigo = models.CharField(
        max_length=10,
        verbose_name="código",
        help_text="Código INEGI (incluye alcaldías de CDMX)",
    )
    nombre = models.CharField(max_length=120, verbose_name="nombre")
    activo = models.BooleanField(default=True, verbose_name="activo")

    class Meta:
        verbose_name = "municipio"
        verbose_name_plural = "municipios"
        ordering = ["estado", "nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["estado", "codigo"],
                name="generales_municipio_estado_codigo_unique",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.codigo} — {self.nombre}"


class DomicilioMixin(models.Model):
    """Campos de domicilio compartidos por Empresa y Sucursal (espejo del legado GEN_*)."""

    calle = models.CharField(max_length=200, blank=True, default="", verbose_name="calle")
    numero_ext = models.CharField(
        max_length=20, blank=True, default="", verbose_name="número exterior"
    )
    numero_int = models.CharField(
        max_length=20, blank=True, default="", verbose_name="número interior"
    )
    colonia = models.CharField(max_length=120, blank=True, default="", verbose_name="colonia")
    codigo_postal = models.CharField(
        max_length=10, blank=True, default="", verbose_name="código postal"
    )
    telefono = models.CharField(max_length=20, blank=True, default="", verbose_name="teléfono")
    pais = models.ForeignKey(
        Pais,
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name="país",
    )
    estado = models.ForeignKey(
        Estado,
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name="estado",
    )
    municipio = models.ForeignKey(
        Municipio,
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name="municipio",
    )

    class Meta:
        abstract = True


class Empresa(AuditableModel, DomicilioMixin):
    """Empresa cliente del ERP (legado: GEN_EMPRESA).

    OOS es multi-empresa: cada cliente del producto es una Empresa y todos
    los datos de negocio cuelgan de ella. Los campos fiscales para CFDI
    (CSD, folios, régimen SAT) se agregan en la Fase 4 junto con CxC.
    """

    clave = models.CharField(
        max_length=20,
        unique=True,
        verbose_name="clave",
        help_text="Identificador interno en MAYÚSCULAS, ej. IDEXA",
    )
    razon_social = models.CharField(max_length=200, verbose_name="razón social")
    nombre_comercial = models.CharField(
        max_length=200, blank=True, default="", verbose_name="nombre comercial"
    )
    rfc = models.CharField(max_length=13, blank=True, default="", verbose_name="RFC")
    email = models.EmailField(blank=True, default="", verbose_name="correo electrónico")
    localidad = models.CharField(max_length=120, blank=True, default="", verbose_name="localidad")
    activo = models.BooleanField(default=True, verbose_name="activo")

    class Meta:
        verbose_name = "empresa"
        verbose_name_plural = "empresas"
        ordering = ["clave"]
        indexes = [
            models.Index(fields=["activo"]),
        ]

    def __str__(self) -> str:
        return f"{self.clave} — {self.razon_social}"


class Sucursal(AuditableModel, DomicilioMixin):
    """Sucursal de una Empresa (legado: GEN_SUCURSAL).

    Los campos de personalización de impresión (logo, posiciones, leyendas)
    se agregan cuando se migren los módulos de Venta y Nómina.
    """

    empresa = models.ForeignKey(
        Empresa,
        on_delete=models.PROTECT,
        related_name="sucursales",
        verbose_name="empresa",
    )
    clave = models.CharField(
        max_length=20,
        verbose_name="clave",
        help_text="Identificador interno dentro de la empresa, ej. MATRIZ, MTY-01",
    )
    nombre = models.CharField(max_length=120, verbose_name="nombre")
    observaciones = models.TextField(blank=True, default="", verbose_name="observaciones")
    activo = models.BooleanField(default=True, verbose_name="activo")

    class Meta:
        verbose_name = "sucursal"
        verbose_name_plural = "sucursales"
        ordering = ["empresa", "clave"]
        constraints = [
            models.UniqueConstraint(
                fields=["empresa", "clave"],
                name="generales_sucursal_empresa_clave_unique",
            ),
        ]
        indexes = [
            models.Index(fields=["empresa"]),
            models.Index(fields=["activo"]),
        ]

    def __str__(self) -> str:
        return f"{self.empresa.clave} / {self.clave} — {self.nombre}"
