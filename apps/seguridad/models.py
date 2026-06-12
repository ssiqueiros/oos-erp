from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinLengthValidator, MinValueValidator
from django.db import models

from apps.generales.abstracts import AuditableModel

# ---------------------------------------------------------------------------
# Núcleo RBAC
# ---------------------------------------------------------------------------


class Responsabilidad(AuditableModel):
    """Módulo del sistema (Seguridad, Generales, Administración, Inventarios...).

    Cada Responsabilidad es una sección del sidebar y agrupa Menús.
    """

    nombre = models.CharField(
        max_length=30,
        unique=True,
        validators=[MinLengthValidator(3)],
        verbose_name="nombre",
    )
    descripcion = models.TextField(blank=True, default="", verbose_name="descripción")
    orden = models.IntegerField(
        unique=True,
        validators=[MinValueValidator(1), MaxValueValidator(99)],
        verbose_name="orden",
        help_text="Orden vertical en el sidebar (1-99)",
    )
    icono = models.CharField(
        max_length=100,
        blank=True,
        default="",
        verbose_name="icono",
        help_text="Nombre del icono Lucide",
    )
    activo = models.BooleanField(default=True, verbose_name="activo")

    class Meta:
        verbose_name = "responsabilidad"
        verbose_name_plural = "responsabilidades"
        ordering = ["orden"]

    def __str__(self) -> str:
        return self.nombre


class Programa(AuditableModel):
    """Pantalla concreta del sistema (o subprograma/función no visible en menú)."""

    class Tipo(models.IntegerChoices):
        PROGRAMA = 0, "Programa"
        SUBPROGRAMA = 1, "Subprograma"
        FUNCION = 2, "Función"

    clave = models.CharField(
        max_length=25,
        unique=True,
        validators=[MinLengthValidator(3)],
        verbose_name="clave",
        help_text="Identificador interno en MAYÚSCULAS (ej. USU_LIST)",
    )
    nombre = models.CharField(max_length=70, verbose_name="nombre")
    descripcion = models.TextField(blank=True, default="", verbose_name="descripción")
    nombre_modulo = models.CharField(
        max_length=45,
        verbose_name="aplicación",
        help_text="Aplicación a la que pertenece (texto libre, para filtros)",
    )
    url_name = models.CharField(
        max_length=45,
        verbose_name="URL name",
        help_text="Django URL name usado por reverse() y el menú dinámico",
    )
    tipo = models.SmallIntegerField(
        choices=Tipo.choices,
        default=Tipo.PROGRAMA,
        verbose_name="tipo",
    )
    activo = models.BooleanField(default=True, verbose_name="activo")

    class Meta:
        verbose_name = "programa"
        verbose_name_plural = "programas"
        ordering = ["clave"]

    def __str__(self) -> str:
        return f"{self.clave} — {self.nombre}"


class Subprograma(AuditableModel):
    """Relación padre-hijo entre Programas.

    El padre debe ser tipo PROGRAMA (0).
    El hijo debe ser tipo SUBPROGRAMA (1) o FUNCION (2).
    """

    programa_padre = models.ForeignKey(
        Programa,
        on_delete=models.PROTECT,
        related_name="subprogramas",
        verbose_name="programa padre",
    )
    programa_hijo = models.ForeignKey(
        Programa,
        on_delete=models.PROTECT,
        related_name="programas_padre",
        limit_choices_to={"tipo__in": [Programa.Tipo.SUBPROGRAMA, Programa.Tipo.FUNCION]},
        verbose_name="programa hijo",
    )
    activo = models.BooleanField(default=True, verbose_name="activo")

    class Meta:
        verbose_name = "subprograma"
        verbose_name_plural = "subprogramas"
        ordering = ["programa_padre", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["programa_padre", "programa_hijo"],
                name="seguridad_subprograma_padre_hijo_unique",
            ),
        ]

    def clean(self) -> None:
        super().clean()
        if self.programa_padre_id and self.programa_padre.tipo != Programa.Tipo.PROGRAMA:
            raise ValidationError(
                {"programa_padre": "El programa padre debe ser de tipo Programa (0)."}
            )
        if self.programa_hijo_id and self.programa_hijo.tipo == Programa.Tipo.PROGRAMA:
            raise ValidationError(
                {"programa_hijo": "El programa hijo debe ser Subprograma (1) o Función (2)."}
            )

    def __str__(self) -> str:
        return f"{self.programa_padre.clave} -> {self.programa_hijo.clave}"


class Menu(AuditableModel):
    """Agrupador de Programas dentro de una Responsabilidad."""

    responsabilidad = models.ForeignKey(
        Responsabilidad,
        on_delete=models.PROTECT,
        related_name="menus",
        verbose_name="responsabilidad",
    )
    nombre = models.CharField(
        max_length=70,
        verbose_name="nombre",
        help_text="Nombre largo identificativo",
    )
    etiqueta = models.CharField(
        max_length=45,
        verbose_name="etiqueta",
        help_text="Texto corto visible en el sidebar",
    )
    icono = models.CharField(
        max_length=100,
        blank=True,
        default="",
        verbose_name="icono",
    )
    orden = models.IntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(99)],
        verbose_name="orden",
    )
    activo = models.BooleanField(default=True, verbose_name="activo")

    class Meta:
        verbose_name = "menú"
        verbose_name_plural = "menús"
        ordering = ["responsabilidad", "orden"]
        constraints = [
            models.UniqueConstraint(
                fields=["responsabilidad", "orden"],
                name="seguridad_menu_responsabilidad_orden_unique",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.responsabilidad.nombre} / {self.etiqueta}"


class MenuPrograma(AuditableModel):
    """Pivote: qué Programas aparecen en cada Menu, con etiqueta y orden propios."""

    menu = models.ForeignKey(
        Menu,
        on_delete=models.PROTECT,
        related_name="programas",
        verbose_name="menú",
    )
    programa = models.ForeignKey(
        Programa,
        on_delete=models.PROTECT,
        related_name="menus",
        verbose_name="programa",
    )
    etiqueta = models.CharField(max_length=45, verbose_name="etiqueta")
    orden = models.IntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(99)],
        verbose_name="orden",
    )
    activo = models.BooleanField(default=True, verbose_name="activo")

    class Meta:
        verbose_name = "programa en menú"
        verbose_name_plural = "programas en menús"
        ordering = ["menu", "orden"]
        constraints = [
            models.UniqueConstraint(
                fields=["menu", "orden"],
                name="seguridad_menuprograma_menu_orden_unique",
            ),
            models.UniqueConstraint(
                fields=["menu", "programa"],
                name="seguridad_menuprograma_menu_programa_unique",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.menu} / {self.etiqueta}"


class Privilegio(AuditableModel):
    """Acción ejecutable sobre un Programa (CONS, ALTA, MOD, DEL, IMP, EXP, AUTORIZAR)."""

    clave = models.CharField(
        max_length=12,
        unique=True,
        validators=[MinLengthValidator(3)],
        verbose_name="clave",
    )
    nombre = models.CharField(
        max_length=45,
        validators=[MinLengthValidator(1)],
        verbose_name="nombre",
    )
    base = models.BooleanField(
        default=False,
        verbose_name="base",
        help_text="Si es True se asigna por default al crear PrivilegioPrograma (botón Asignar base)",
    )
    orden = models.IntegerField(default=0, verbose_name="orden")
    activo = models.BooleanField(default=True, verbose_name="activo")

    class Meta:
        verbose_name = "privilegio"
        verbose_name_plural = "privilegios"
        ordering = ["-base", "orden", "clave"]

    def __str__(self) -> str:
        return f"{self.clave} — {self.nombre}"


class PrivilegioPrograma(AuditableModel):
    """Pivote: qué privilegios existen para cada Programa."""

    privilegio = models.ForeignKey(
        Privilegio,
        on_delete=models.PROTECT,
        related_name="programas",
        verbose_name="privilegio",
    )
    programa = models.ForeignKey(
        Programa,
        on_delete=models.PROTECT,
        related_name="privilegios",
        verbose_name="programa",
    )
    activo = models.BooleanField(default=True, verbose_name="activo")

    class Meta:
        verbose_name = "privilegio de programa"
        verbose_name_plural = "privilegios de programa"
        ordering = ["programa", "privilegio"]
        constraints = [
            models.UniqueConstraint(
                fields=["privilegio", "programa"],
                name="seguridad_privilegioprograma_privilegio_programa_unique",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.programa.clave} / {self.privilegio.clave}"


# ---------------------------------------------------------------------------
# Asignaciones a usuario
# ---------------------------------------------------------------------------


class ResponsabilidadUsuario(AuditableModel):
    """Asignación de un módulo (Responsabilidad) a un usuario."""

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="responsabilidades_usuario",
        verbose_name="usuario",
    )
    responsabilidad = models.ForeignKey(
        Responsabilidad,
        on_delete=models.PROTECT,
        related_name="usuarios",
        verbose_name="responsabilidad",
    )

    class Meta:
        verbose_name = "responsabilidad de usuario"
        verbose_name_plural = "responsabilidades de usuario"
        ordering = ["usuario", "responsabilidad"]
        constraints = [
            models.UniqueConstraint(
                fields=["usuario", "responsabilidad"],
                name="seguridad_respusuario_usuario_responsabilidad_unique",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.usuario} / {self.responsabilidad.nombre}"


class ResponsabilidadUsuarioPrivilegio(AuditableModel):
    """Asignación granular: qué privilegios concretos tiene un usuario dentro de su rol."""

    responsabilidad_usuario = models.ForeignKey(
        ResponsabilidadUsuario,
        on_delete=models.PROTECT,
        related_name="privilegios",
        verbose_name="responsabilidad-usuario",
    )
    privilegio_programa = models.ForeignKey(
        PrivilegioPrograma,
        on_delete=models.PROTECT,
        related_name="asignaciones",
        verbose_name="privilegio-programa",
    )

    class Meta:
        verbose_name = "privilegio asignado"
        verbose_name_plural = "privilegios asignados"
        ordering = ["responsabilidad_usuario", "privilegio_programa"]
        constraints = [
            models.UniqueConstraint(
                fields=["responsabilidad_usuario", "privilegio_programa"],
                name="seguridad_rup_respusuario_privprograma_unique",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.responsabilidad_usuario} -> {self.privilegio_programa}"


class UsuarioSucursal(AuditableModel):
    """Asignación de Sucursales visibles a un usuario (multi-sucursal visibility)."""

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="sucursales_asignadas",
        verbose_name="usuario",
    )
    sucursal = models.ForeignKey(
        "generales.Sucursal",
        on_delete=models.PROTECT,
        related_name="usuarios_asignados",
        verbose_name="sucursal",
    )

    class Meta:
        verbose_name = "sucursal de usuario"
        verbose_name_plural = "sucursales de usuario"
        ordering = ["usuario", "sucursal"]
        constraints = [
            models.UniqueConstraint(
                fields=["usuario", "sucursal"],
                name="seguridad_usuariosucursal_usuario_sucursal_unique",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.usuario} / {self.sucursal}"


class ConfiguracionCorreoUsuario(AuditableModel):
    """Configuración SMTP por usuario para enviar correos desde su cuenta personal."""

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="config_correo",
        verbose_name="usuario",
    )
    email = models.EmailField(
        max_length=254,
        verbose_name="correo",
        help_text="Email desde el que se envían correos (obligatorio)",
    )
    password_cifrado = models.BinaryField(
        null=True,
        blank=True,
        verbose_name="contraseña cifrada",
        help_text="Fernet con settings.FERNET_KEY",
    )
    verificada = models.BooleanField(default=False, verbose_name="verificada")
    fecha_ultima_verificacion = models.DateTimeField(
        null=True, blank=True, verbose_name="fecha última verificación"
    )
    activo = models.BooleanField(default=True, verbose_name="activo")

    class Meta:
        verbose_name = "configuración de correo de usuario"
        verbose_name_plural = "configuraciones de correo de usuario"

    def __str__(self) -> str:
        return f"{self.usuario} <{self.email}>"


# ---------------------------------------------------------------------------
# Parámetros globales
# ---------------------------------------------------------------------------


class Parametro(AuditableModel):
    """Catálogo genérico de parámetros de configuración (todo el sistema)."""

    class TipoDato(models.TextChoices):
        STRING = "string", "Cadena"
        INT = "int", "Entero"
        BOOL = "bool", "Booleano"
        JSON = "json", "JSON"
        DURATION = "duration", "Duración"

    clave = models.CharField(
        max_length=60,
        unique=True,
        validators=[MinLengthValidator(3)],
        verbose_name="clave",
    )
    nombre = models.CharField(max_length=120, verbose_name="nombre")
    descripcion = models.TextField(blank=True, default="", verbose_name="descripción")
    valor = models.TextField(blank=True, default="", verbose_name="valor")
    tipo_dato = models.CharField(
        max_length=20,
        choices=TipoDato.choices,
        default=TipoDato.STRING,
        verbose_name="tipo de dato",
    )
    categoria = models.CharField(
        max_length=30,
        default="general",
        verbose_name="categoría",
        help_text="Texto libre para agrupar en UI (ej. password, mfa, login, mail)",
    )
    activo = models.BooleanField(default=True, verbose_name="activo")

    class Meta:
        verbose_name = "parámetro"
        verbose_name_plural = "parámetros"
        ordering = ["categoria", "clave"]

    def __str__(self) -> str:
        return f"{self.clave} = {self.valor}"


# ---------------------------------------------------------------------------
# Auditoría operativa
# ---------------------------------------------------------------------------


class BitacoraAcceso(models.Model):
    """Log de eventos de autenticación (no usa AuditableModel)."""

    class Tipo(models.TextChoices):
        LOGIN_OK = "LOGIN_OK", "Login exitoso"
        LOGIN_FALLIDO = "LOGIN_FALLIDO", "Login fallido"
        LOGOUT = "LOGOUT", "Logout"
        SESION_EXPIRADA = "SESION_EXPIRADA", "Sesión expirada"
        CUENTA_BLOQUEADA = "CUENTA_BLOQUEADA", "Cuenta bloqueada"
        PASSWORD_RESET = "PASSWORD_RESET", "Password reseteado"
        PASSWORD_CHANGED = "PASSWORD_CHANGED", "Password cambiado"
        MFA_OK = "MFA_OK", "MFA exitoso"
        MFA_FALLIDO = "MFA_FALLIDO", "MFA fallido"

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="accesos",
        verbose_name="usuario",
    )
    username_intentado = models.CharField(max_length=150, verbose_name="username intentado")
    tipo = models.CharField(max_length=30, choices=Tipo.choices, verbose_name="tipo")
    session_key = models.CharField(
        max_length=40, blank=True, default="", verbose_name="session key"
    )
    ip = models.CharField(max_length=45, blank=True, default="", verbose_name="IP")
    user_agent = models.TextField(blank=True, default="", verbose_name="user agent")
    motivo = models.TextField(blank=True, default="", verbose_name="motivo")
    fecha_hora = models.DateTimeField(auto_now_add=True, verbose_name="fecha y hora")

    class Meta:
        verbose_name = "bitácora de acceso"
        verbose_name_plural = "bitácoras de acceso"
        ordering = ["-fecha_hora"]
        indexes = [
            models.Index(fields=["usuario"]),
            models.Index(fields=["-fecha_hora"]),
            models.Index(fields=["tipo", "-fecha_hora"]),
            models.Index(fields=["session_key"]),
        ]

    def __str__(self) -> str:
        return f"{self.fecha_hora:%Y-%m-%d %H:%M} {self.tipo} {self.username_intentado}"


class BitacoraAccion(models.Model):
    """Log operacional de acciones de usuario (no usa AuditableModel)."""

    class Accion(models.TextChoices):
        CREATE = "CREATE", "Crear"
        READ = "READ", "Leer"
        UPDATE = "UPDATE", "Modificar"
        DELETE = "DELETE", "Eliminar"
        EXPORT = "EXPORT", "Exportar"
        PRINT = "PRINT", "Imprimir"
        LOGIN_BUSINESS = "LOGIN_BUSINESS", "Acceso de negocio"
        AUTORIZAR = "AUTORIZAR", "Autorizar"
        EJECUTAR = "EJECUTAR", "Ejecutar"
        REENVIAR_LINK = "REENVIAR_LINK", "Reenviar link de activación"
        INACTIVAR = "INACTIVAR", "Inactivar cuenta"
        REACTIVAR = "REACTIVAR", "Reactivar cuenta"
        RESETEAR_2FA = "RESETEAR_2FA", "Resetear 2FA"
        CANCELAR_INVITACION = "CANCELAR_INVITACION", "Cancelar invitación"
        RESTABLECER_PWD = "RESTABLECER_PWD", "Restablecer contraseña"

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="acciones",
        verbose_name="usuario",
    )
    programa = models.ForeignKey(
        Programa,
        on_delete=models.PROTECT,
        related_name="acciones",
        verbose_name="programa",
    )
    subprograma = models.ForeignKey(
        Programa,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="acciones_como_subprograma",
        verbose_name="subprograma",
    )
    privilegio = models.ForeignKey(
        Privilegio,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="acciones",
        verbose_name="privilegio",
    )
    session_key = models.CharField(
        max_length=40, blank=True, default="", verbose_name="session key"
    )
    tabla_afectada = models.CharField(
        max_length=60, blank=True, default="", verbose_name="tabla afectada"
    )
    registro_id = models.BigIntegerField(null=True, blank=True, verbose_name="ID del registro")
    accion = models.CharField(max_length=20, choices=Accion.choices, verbose_name="acción")
    datos_antes = models.JSONField(null=True, blank=True, verbose_name="datos antes")
    datos_despues = models.JSONField(null=True, blank=True, verbose_name="datos después")
    descripcion = models.TextField(blank=True, default="", verbose_name="descripción")
    ip = models.CharField(max_length=45, blank=True, default="", verbose_name="IP")
    fecha_hora = models.DateTimeField(auto_now_add=True, verbose_name="fecha y hora")

    class Meta:
        verbose_name = "bitácora de acción"
        verbose_name_plural = "bitácoras de acción"
        ordering = ["-fecha_hora"]
        indexes = [
            models.Index(fields=["usuario"]),
            models.Index(fields=["-fecha_hora"]),
            models.Index(fields=["tabla_afectada", "registro_id"]),
            models.Index(fields=["programa"]),
            models.Index(fields=["session_key"]),
        ]

    def __str__(self) -> str:
        return f"{self.fecha_hora:%Y-%m-%d %H:%M} {self.accion} {self.programa.clave}"


# ---------------------------------------------------------------------------
# Seguridad operativa
# ---------------------------------------------------------------------------


class HistorialPassword(models.Model):
    """Histórico de hashes de password (anti-reuso). No usa AuditableModel."""

    class Motivo(models.TextChoices):
        USUARIO_VOLUNTARIO = "USUARIO_VOLUNTARIO", "Voluntario"
        EXPIRACION = "EXPIRACION", "Expiración"
        ADMIN_RESET = "ADMIN_RESET", "Reset por admin"
        MFA_RECOVERY = "MFA_RECOVERY", "Recuperación MFA"
        BLOQUEO_REACTIVADO = "BLOQUEO_REACTIVADO", "Bloqueo reactivado"

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="historial_passwords",
        verbose_name="usuario",
    )
    password_hash = models.CharField(max_length=128, verbose_name="hash")
    motivo_cambio = models.CharField(
        max_length=30, choices=Motivo.choices, verbose_name="motivo de cambio"
    )
    fecha_cambio = models.DateTimeField(auto_now_add=True, verbose_name="fecha de cambio")

    class Meta:
        verbose_name = "historial de password"
        verbose_name_plural = "historiales de password"
        ordering = ["-fecha_cambio"]
        indexes = [
            models.Index(fields=["usuario", "-fecha_cambio"]),
        ]

    def __str__(self) -> str:
        return f"{self.usuario} {self.fecha_cambio:%Y-%m-%d} ({self.motivo_cambio})"


class SegundoFactor(AuditableModel):
    """Configuración MFA/2FA por usuario."""

    class Tipo(models.TextChoices):
        TOTP = "TOTP", "TOTP"
        SMS = "SMS", "SMS"
        EMAIL = "EMAIL", "Email"

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="segundo_factor",
        verbose_name="usuario",
    )
    tipo = models.CharField(
        max_length=20, choices=Tipo.choices, default=Tipo.TOTP, verbose_name="tipo"
    )
    secret_cifrado = models.TextField(
        verbose_name="secret cifrado",
        help_text="Secret TOTP cifrado con Fernet (settings.FERNET_KEY)",
    )
    activo = models.BooleanField(
        default=False,
        verbose_name="activo",
        help_text="True cuando el usuario completó la configuración inicial",
    )
    codigos_backup = models.JSONField(
        null=True,
        blank=True,
        verbose_name="códigos de respaldo",
        help_text="Array de códigos hashed (cantidad = Parametro.MFA_BACKUP_CODES_COUNT)",
    )
    fecha_activacion = models.DateTimeField(
        null=True, blank=True, verbose_name="fecha de activación"
    )
    ultima_verificacion_exitosa = models.DateTimeField(
        null=True, blank=True, verbose_name="última verificación exitosa"
    )
    ultima_verificacion_fallida = models.DateTimeField(
        null=True, blank=True, verbose_name="última verificación fallida"
    )
    contador_fallidos = models.IntegerField(default=0, verbose_name="contador de fallidos")
    bloqueado_hasta = models.DateTimeField(null=True, blank=True, verbose_name="bloqueado hasta")

    class Meta:
        verbose_name = "segundo factor"
        verbose_name_plural = "segundos factores"

    def __str__(self) -> str:
        return f"{self.usuario} ({self.tipo}, {'activo' if self.activo else 'pendiente'})"
