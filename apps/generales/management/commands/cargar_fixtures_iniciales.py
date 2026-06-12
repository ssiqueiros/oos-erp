"""
Carga fixtures iniciales para OOS 2.0 Fase 1.

Es idempotente: se puede ejecutar varias veces sin duplicar registros.
NO carga municipios (~2,500 INEGI) — eso requiere CSV oficial y se hace aparte.

Uso:
    docker compose exec web python manage.py cargar_fixtures_iniciales
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.generales.models import Estado, Pais
from apps.seguridad.models import Parametro, Privilegio, Programa, Responsabilidad

PAISES = [
    {"codigo": "MEX", "nombre": "México"},
]

ESTADOS_MEXICO = [
    ("AGS", "Aguascalientes"),
    ("BC", "Baja California"),
    ("BCS", "Baja California Sur"),
    ("CAM", "Campeche"),
    ("CHIS", "Chiapas"),
    ("CHIH", "Chihuahua"),
    ("CDMX", "Ciudad de México"),
    ("COAH", "Coahuila"),
    ("COL", "Colima"),
    ("DGO", "Durango"),
    ("GTO", "Guanajuato"),
    ("GRO", "Guerrero"),
    ("HGO", "Hidalgo"),
    ("JAL", "Jalisco"),
    ("MEX", "Estado de México"),
    ("MICH", "Michoacán"),
    ("MOR", "Morelos"),
    ("NAY", "Nayarit"),
    ("NL", "Nuevo León"),
    ("OAX", "Oaxaca"),
    ("PUE", "Puebla"),
    ("QRO", "Querétaro"),
    ("QROO", "Quintana Roo"),
    ("SLP", "San Luis Potosí"),
    ("SIN", "Sinaloa"),
    ("SON", "Sonora"),
    ("TAB", "Tabasco"),
    ("TAMS", "Tamaulipas"),
    ("TLAX", "Tlaxcala"),
    ("VER", "Veracruz"),
    ("YUC", "Yucatán"),
    ("ZAC", "Zacatecas"),
]

PRIVILEGIOS = [
    {"clave": "CONS", "nombre": "Consultar", "base": True, "orden": 10},
    {"clave": "ALTA", "nombre": "Dar de alta", "base": True, "orden": 20},
    {"clave": "MOD", "nombre": "Modificar", "base": True, "orden": 30},
    {"clave": "DEL", "nombre": "Eliminar", "base": True, "orden": 40},
    {"clave": "EXP", "nombre": "Exportar", "base": True, "orden": 50},
    {"clave": "IMP", "nombre": "Imprimir", "base": False, "orden": 60},
    {"clave": "AUTORIZAR", "nombre": "Autorizar", "base": False, "orden": 70},
]

PROGRAMAS = [
    {
        "clave": "SEG_DASHBOARD_LIST",
        "nombre": "Dashboard del módulo Seguridad",
        "descripcion": (
            "Pantalla resumen del módulo Seguridad con KPIs (usuarios activos, "
            "sesiones, intentos fallidos, cobertura 2FA, contraseñas por caducar), "
            "chart de logins de los últimos 7 días, distribución por tipo de usuario "
            "y listas de pendientes / sospechosos / bitácora reciente."
        ),
        "nombre_modulo": "Seguridad",
        "url_name": "seguridad:dashboard_seguridad",
    },
    {
        "clave": "SEG_TIPOS_USUARIO_LIST",
        "nombre": "Tipos de usuario",
        "descripcion": "Catálogo de tipos de usuario (políticas de password y 2FA por tipo).",
        "nombre_modulo": "Seguridad",
        "url_name": "accounts:tipos_usuario_list",
    },
    {
        "clave": "SEG_USUARIOS_LIST",
        "nombre": "Usuarios",
        "descripcion": "Administración de cuentas de usuario (alta, edición, activación, 2FA).",
        "nombre_modulo": "Seguridad",
        "url_name": "accounts:usuarios_list",
    },
    {
        "clave": "SEG_PROGRAMAS_LIST",
        "nombre": "Programas",
        "descripcion": (
            "Catálogo global de programas, subprogramas y funciones del sistema; "
            "incluye gestión de privilegios disponibles y jerarquía padre-hijo."
        ),
        "nombre_modulo": "Seguridad",
        "url_name": "seguridad:programa_list",
    },
    {
        "clave": "SEG_RESPONSABILIDAD_LIST",
        "nombre": "Responsabilidades",
        "descripcion": (
            "Centro de comando de Responsabilidades: lista + alta/edición de "
            "datos básicos. Las vistas de matriz de privilegios y editor de menús "
            "se entregan en hitos posteriores de la misma épica."
        ),
        "nombre_modulo": "Seguridad",
        "url_name": "seguridad:responsabilidades_list",
    },
    {
        "clave": "SEG_ACCESOS_USUARIO_LIST",
        "nombre": "Accesos del usuario",
        "descripcion": (
            "Reporte consolidado read-only de todas las responsabilidades, "
            "menús, programas y privilegios asignados a un usuario."
        ),
        "nombre_modulo": "Seguridad",
        "url_name": "seguridad:accesos_usuario_list",
    },
    {
        "clave": "SEG_BITACORA_ACCESO_LIST",
        "nombre": "Bitácora de acceso",
        "descripcion": (
            "Viewer read-only de eventos de autenticación (login OK/fallido, "
            "logout, sesión expirada, MFA, password reset). Filtros por rango "
            "de fecha, tipo, usuario e IP. Export a Excel del rango filtrado."
        ),
        "nombre_modulo": "Seguridad",
        "url_name": "seguridad:bitacora_acceso_list",
    },
    {
        "clave": "SEG_BITACORA_ACCION_LIST",
        "nombre": "Bitácora de acción",
        "descripcion": (
            "Viewer read-only de acciones operativas (CREATE/UPDATE/DELETE/"
            "EXPORT/AUTORIZAR/etc.) con diff JSON datos_antes vs datos_despues "
            "en slideover lateral. Filtros por rango de fecha, usuario, "
            "programa, tabla afectada y acción."
        ),
        "nombre_modulo": "Seguridad",
        "url_name": "seguridad:bitacora_accion_list",
    },
    {
        "clave": "GEN_EMPRESAS_LIST",
        "nombre": "Empresas",
        "descripcion": (
            "Catálogo de empresas del sistema (clientes del producto). "
            "Administración reservada a usuarios del producto OOS."
        ),
        "nombre_modulo": "Generales",
        "url_name": "generales:empresas_list",
    },
    {
        "clave": "GEN_SUCURSALES_LIST",
        "nombre": "Sucursales",
        "descripcion": "Catálogo de sucursales por empresa.",
        "nombre_modulo": "Generales",
        "url_name": "generales:sucursales_list",
    },
]

RESPONSABILIDADES = [
    {
        "nombre": "Seguridad",
        "descripcion": "Administración de usuarios, roles y privilegios del sistema.",
        "orden": 10,
        "icono": "shield",
    },
    {
        "nombre": "Generales",
        "descripcion": "Catálogos generales del sistema (empresas, sucursales, geografía).",
        "orden": 20,
        "icono": "folder",
    },
]

PARAMETROS = [
    ("SESSION_TIMEOUT_MIN", "Timeout de sesión (minutos)", "60", "int", "session"),
    ("FORCE_LOGOUT_ON_PASS_CHANGE", "Forzar logout al cambiar password", "true", "bool", "session"),
    ("PASSWORD_MIN_LENGTH", "Longitud mínima de password", "10", "int", "password"),
    ("PASSWORD_REQUIRE_UPPER", "Password requiere mayúscula", "true", "bool", "password"),
    ("PASSWORD_REQUIRE_LOWER", "Password requiere minúscula", "true", "bool", "password"),
    ("PASSWORD_REQUIRE_NUMBER", "Password requiere número", "true", "bool", "password"),
    ("PASSWORD_REQUIRE_SYMBOL", "Password requiere símbolo", "false", "bool", "password"),
    ("PASSWORD_EXPIRY_DAYS", "Vigencia de password (días)", "90", "int", "password"),
    ("PASSWORD_HISTORY_SIZE", "Cantidad de passwords históricos a guardar", "5", "int", "password"),
    ("MAX_LOGIN_ATTEMPTS", "Máximo de intentos fallidos antes de bloqueo", "5", "int", "login"),
    ("LOCKOUT_DURATION_MIN", "Duración del bloqueo (minutos)", "15", "int", "login"),
    (
        "INTENTOS_FALLIDOS_RESET_HORAS",
        "Horas sin actividad tras las cuales el contador de intentos se reinicia",
        "24",
        "int",
        "login",
    ),
    ("MFA_REQUIRED", "MFA obligatorio para todos los usuarios", "false", "bool", "mfa"),
    ("MFA_GRACE_DAYS", "Días de gracia antes de exigir MFA", "30", "int", "mfa"),
    ("MFA_BACKUP_CODES_COUNT", "Cantidad de códigos de respaldo MFA", "10", "int", "mfa"),
    (
        "MFA_MAX_FAILED_ATTEMPTS",
        "Máximo de intentos MFA fallidos antes de bloqueo",
        "5",
        "int",
        "mfa",
    ),
    (
        "MFA_LOCKOUT_DURATION_MIN",
        "Duración del bloqueo del SegundoFactor tras superar MFA_MAX_FAILED_ATTEMPTS (minutos)",
        "15",
        "int",
        "mfa",
    ),
    (
        "MFA_EMAIL_OTP_TTL_MIN",
        "Vigencia del código OTP enviado por correo (minutos)",
        "10",
        "int",
        "mfa",
    ),
    (
        "MFA_EMAIL_OTP_RESEND_SEC",
        "Cooldown entre reenvíos del OTP por correo (segundos)",
        "45",
        "int",
        "mfa",
    ),
    ("AUDIT_RETENTION_DAYS", "Días de retención de bitácoras", "365", "int", "audit"),
    (
        "LOGIN_LOG_FAILED_ONLY",
        "Solo registrar logins fallidos (no exitosos)",
        "false",
        "bool",
        "audit",
    ),
    ("SMTP_HOST", "Servidor SMTP", "smtp.oos.com.mx", "string", "mail"),
    ("SMTP_PORT", "Puerto SMTP", "587", "int", "mail"),
    ("SMTP_USE_TLS", "Usar TLS en SMTP", "true", "bool", "mail"),
    ("SMTP_DEFAULT_FROM", "Correo remitente del sistema", "no-reply@oos.com.mx", "string", "mail"),
    (
        "EMAIL_DOMAINS_ALLOWED",
        "Dominios de correo permitidos al dar de alta usuarios (CSV)",
        "oos.mx",
        "string",
        "mail",
    ),
]


class Command(BaseCommand):
    help = (
        "Carga fixtures iniciales (Pais, Estado, Privilegio, Programa, Responsabilidad, Parametro)."
    )

    @transaction.atomic
    def handle(self, *args, **options):
        self._cargar_paises()
        self._cargar_estados()
        self._cargar_privilegios()
        self._cargar_programas()
        self._cargar_responsabilidades()
        self._cargar_parametros()
        self.stdout.write(self.style.SUCCESS("Fixtures iniciales cargados correctamente."))

    def _cargar_paises(self):
        creados = 0
        for data in PAISES:
            _, created = Pais.objects.get_or_create(
                codigo=data["codigo"],
                defaults={"nombre": data["nombre"]},
            )
            if created:
                creados += 1
        self.stdout.write(f"  Pais: {creados} creados, {len(PAISES) - creados} ya existían")

    def _cargar_estados(self):
        mexico = Pais.objects.get(codigo="MEX")
        creados = 0
        for codigo, nombre in ESTADOS_MEXICO:
            _, created = Estado.objects.get_or_create(
                pais=mexico,
                codigo=codigo,
                defaults={"nombre": nombre},
            )
            if created:
                creados += 1
        self.stdout.write(
            f"  Estado (México): {creados} creados, {len(ESTADOS_MEXICO) - creados} ya existían"
        )

    def _cargar_privilegios(self):
        creados = 0
        for data in PRIVILEGIOS:
            _, created = Privilegio.objects.get_or_create(
                clave=data["clave"],
                defaults={
                    "nombre": data["nombre"],
                    "base": data["base"],
                    "orden": data["orden"],
                },
            )
            if created:
                creados += 1
        self.stdout.write(
            f"  Privilegio: {creados} creados, {len(PRIVILEGIOS) - creados} ya existían"
        )

    def _cargar_programas(self):
        creados = 0
        for data in PROGRAMAS:
            _, created = Programa.objects.get_or_create(
                clave=data["clave"],
                defaults={
                    "nombre": data["nombre"],
                    "descripcion": data["descripcion"],
                    "nombre_modulo": data["nombre_modulo"],
                    "url_name": data["url_name"],
                    "tipo": Programa.Tipo.PROGRAMA,
                },
            )
            if created:
                creados += 1
        self.stdout.write(f"  Programa: {creados} creados, {len(PROGRAMAS) - creados} ya existían")

    def _cargar_responsabilidades(self):
        creados = 0
        for data in RESPONSABILIDADES:
            _, created = Responsabilidad.objects.get_or_create(
                nombre=data["nombre"],
                defaults={
                    "descripcion": data["descripcion"],
                    "orden": data["orden"],
                    "icono": data["icono"],
                },
            )
            if created:
                creados += 1
        self.stdout.write(
            f"  Responsabilidad: {creados} creadas, {len(RESPONSABILIDADES) - creados} ya existían"
        )

    def _cargar_parametros(self):
        creados = 0
        for clave, nombre, valor, tipo_dato, categoria in PARAMETROS:
            _, created = Parametro.objects.get_or_create(
                clave=clave,
                defaults={
                    "nombre": nombre,
                    "valor": valor,
                    "tipo_dato": tipo_dato,
                    "categoria": categoria,
                },
            )
            if created:
                creados += 1
        self.stdout.write(
            f"  Parametro: {creados} creados, {len(PARAMETROS) - creados} ya existían"
        )
