from django.contrib.auth.models import AbstractUser
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.db import models

from apps.generales.abstracts import AuditableModel


class TipoUsuario(AuditableModel):
    """Categoría del Usuario (Admin, Director, Empleado, Invitado, ...).

    Lleva atributos descriptivos por categoría, como la política de caducidad
    de password. La aplicación de esa política (forzar cambio al expirar) vive
    en la lógica de autenticación, no en este modelo.
    """

    clave = models.CharField(
        max_length=20,
        unique=True,
        verbose_name="clave",
        help_text="Identificador en mayúsculas, ej. ADMIN, DIRECTOR, EMPLEADO, INVITADO",
    )
    nombre = models.CharField(
        max_length=80,
        verbose_name="nombre",
    )
    COLOR_CHOICES = [
        ("success", "Verde"),
        ("warning", "Ámbar"),
        ("danger", "Rojo"),
        ("info", "Azul"),
        ("neutral", "Gris"),
    ]
    color = models.CharField(
        max_length=20,
        choices=COLOR_CHOICES,
        default="neutral",
        verbose_name="color",
        help_text="Token semántico para badges y donut del dashboard. El HEX vive en oos-theme.css.",
    )
    dias_caducidad_password = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="días de caducidad del password",
        help_text="Después de cuántos días debe cambiar el password. Vacío = nunca caduca.",
    )
    dias_aviso_caducidad = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="días de aviso previo a la caducidad",
        help_text="Cuántos días antes de expirar se envía el correo de aviso. Vacío = sin aviso.",
    )
    requiere_mfa = models.BooleanField(
        default=False,
        verbose_name="requiere 2FA",
        help_text="Si está activo, el usuario de este tipo no puede desactivar 2FA desde Mi cuenta.",
    )
    activo = models.BooleanField(default=True, verbose_name="activo")

    class Meta:
        verbose_name = "tipo de usuario"
        verbose_name_plural = "tipos de usuario"
        ordering = ["clave"]

    def __str__(self) -> str:
        return f"{self.clave} — {self.nombre}"


class Usuario(AbstractUser, AuditableModel):
    """Usuario del sistema OOS 2.0.

    Extiende AbstractUser de Django con campos propios OOS.
    USERNAME_FIELD = "username" (default de AbstractUser).
    El soft delete único es `is_active` heredado de AbstractUser.
    Multi-empresa: todo usuario de negocio pertenece a una Empresa; solo los
    superusuarios del producto (soporte OOS) pueden no tener empresa.
    """

    username = models.CharField(
        max_length=150,
        unique=True,
        validators=[UnicodeUsernameValidator()],
        verbose_name="usuario",
        help_text="Identificador único para iniciar sesión. Máximo 150 caracteres.",
        error_messages={"unique": "Ya existe un usuario con ese identificador."},
    )
    clave_empleado = models.CharField(
        max_length=10,
        null=True,
        blank=True,
        unique=True,
        verbose_name="clave de empleado",
        help_text="Identificador interno OOS (opcional)",
    )
    celular = models.CharField(
        max_length=20,
        blank=True,
        default="",
        verbose_name="celular",
    )
    foto = models.ImageField(
        upload_to="usuarios/fotos/%Y/%m/",
        null=True,
        blank=True,
        verbose_name="foto",
    )
    tipo_usuario = models.ForeignKey(
        "accounts.TipoUsuario",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="usuarios",
        verbose_name="tipo de usuario",
    )
    empresa = models.ForeignKey(
        "generales.Empresa",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="usuarios",
        verbose_name="empresa",
        help_text="Empresa a la que pertenece el usuario. Vacío solo para superusuarios del producto.",
    )
    sucursales = models.ManyToManyField(
        "generales.Sucursal",
        through="seguridad.UsuarioSucursal",
        # through_fields es necesario porque UsuarioSucursal (AuditableModel)
        # tiene además los FKs de auditoría creado_por/modificado_por a Usuario.
        through_fields=("usuario", "sucursal"),
        related_name="usuarios",
        verbose_name="sucursales",
        blank=True,
    )
    ESTADO_CHOICES = [
        ("active", "Activo"),
        ("pending", "Pendiente"),
        ("inactive", "Inactivo"),
    ]
    estado = models.CharField(
        max_length=10,
        choices=ESTADO_CHOICES,
        default="pending",
        verbose_name="estado",
        help_text="Estado de la cuenta. Fuente de verdad; is_active se deriva (active → True, resto → False).",
    )
    intentos_fallidos = models.IntegerField(
        default=0,
        verbose_name="intentos fallidos",
        help_text="Conteo de logins fallidos consecutivos",
    )
    bloqueado_hasta = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="bloqueado hasta",
        help_text="Si bloqueado, cuándo vence el bloqueo",
    )
    fecha_ultimo_intento_fallido = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="fecha del último intento fallido",
        help_text=(
            "Marca el último login fallido. Si pasa la ventana configurada "
            "(Parametro INTENTOS_FALLIDOS_RESET_HORAS) sin actividad, el "
            "contador de intentos se reinicia al siguiente fallo."
        ),
    )
    fecha_ultimo_cambio_password = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="fecha último cambio de password",
    )
    fecha_link_activacion = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="fecha del último link de activación enviado",
    )
    link_activacion_expira = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="fecha de expiración del link de activación",
        help_text="TTL típico: 1 hora desde el envío.",
    )

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"
        ordering = ["username"]

    def save(self, *args, **kwargs):
        """Sincroniza is_active con `estado` (active=True, resto=False)."""
        self.is_active = self.estado == "active"
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        if self.clave_empleado:
            return f"{self.clave_empleado} — {self.get_full_name() or self.username}"
        return self.get_full_name() or self.username
