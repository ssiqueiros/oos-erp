import re

from rest_framework import serializers

from apps.accounts.models import TipoUsuario, Usuario
from apps.seguridad.parametros import get_email_domains_allowed

EMAIL_LOCAL_REGEX = re.compile(r"^[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}$")
USERNAME_REGEX = re.compile(r"^[a-z0-9._-]+$")


class TipoUsuarioSerializer(serializers.ModelSerializer):
    """Serializer del CRUD Tipos de usuario."""

    class Meta:
        model = TipoUsuario
        fields = (
            "id",
            "clave",
            "nombre",
            "color",
            "dias_caducidad_password",
            "dias_aviso_caducidad",
            "requiere_mfa",
            "activo",
            "fecha_alta",
            "fecha_modificacion",
        )
        read_only_fields = ("id", "fecha_alta", "fecha_modificacion")

    def validate_clave(self, value: str) -> str:
        value = (value or "").strip().upper()
        if len(value) < 3:
            raise serializers.ValidationError("La clave debe tener al menos 3 caracteres.")
        return value

    def validate_nombre(self, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("El nombre es obligatorio.")
        return value


class UsuarioSerializer(serializers.ModelSerializer):
    """Serializer del CRUD Usuarios (épica 1.8).

    - No expone `password` (el admin no establece contraseñas; el usuario
      la fija al activar la cuenta).
    - `username` se valida manualmente (sin UniqueValidator default) para
      poder devolver el mensaje "Ya existe un usuario con ese identificador."
    - `tipo_usuario_clave` y `tipo_usuario_color` se exponen read-only para
      que el grid pinte el badge sin doble query.
    - `tiene_2fa` lee `usuario.segundo_factor.activo` si existe.
    """

    username = serializers.CharField(
        max_length=150,
        help_text="Identificador único para iniciar sesión",
    )
    email = serializers.EmailField(required=True, allow_blank=False)
    tipo_usuario_clave = serializers.CharField(
        source="tipo_usuario.clave", read_only=True, default=None
    )
    tipo_usuario_nombre = serializers.CharField(
        source="tipo_usuario.nombre", read_only=True, default=None
    )
    tipo_usuario_color = serializers.CharField(
        source="tipo_usuario.color", read_only=True, default=None
    )
    nombre_completo = serializers.SerializerMethodField()
    tiene_2fa = serializers.SerializerMethodField()

    class Meta:
        model = Usuario
        fields = (
            "id",
            "username",
            "first_name",
            "last_name",
            "nombre_completo",
            "email",
            "celular",
            "clave_empleado",
            "foto",
            "tipo_usuario",
            "tipo_usuario_clave",
            "tipo_usuario_nombre",
            "tipo_usuario_color",
            "estado",
            "tiene_2fa",
            "last_login",
            "fecha_link_activacion",
            "link_activacion_expira",
            "fecha_alta",
            "fecha_modificacion",
        )
        read_only_fields = (
            "id",
            "last_login",
            "fecha_link_activacion",
            "link_activacion_expira",
            "fecha_alta",
            "fecha_modificacion",
        )

    def get_nombre_completo(self, obj: Usuario) -> str:
        return obj.get_full_name() or obj.username

    def get_tiene_2fa(self, obj: Usuario) -> bool:
        factor = getattr(obj, "segundo_factor", None)
        return bool(factor and factor.activo)

    def validate_username(self, value: str) -> str:
        value = (value or "").strip().lower()
        if not value:
            raise serializers.ValidationError("El nombre de usuario es obligatorio.")
        if len(value) < 3:
            raise serializers.ValidationError(
                "El nombre de usuario debe tener al menos 3 caracteres."
            )
        if len(value) > 150:
            raise serializers.ValidationError(
                "El nombre de usuario no puede exceder 150 caracteres."
            )
        if not USERNAME_REGEX.match(value):
            raise serializers.ValidationError(
                "Solo se permiten letras minúsculas, números, punto, guion y guion bajo."
            )
        qs = Usuario.objects.filter(username=value)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ya existe un usuario con ese identificador.")
        return value

    def validate_email(self, value: str) -> str:
        value = (value or "").strip().lower()
        if not EMAIL_LOCAL_REGEX.match(value):
            raise serializers.ValidationError("El correo no es válido.")
        dominios = get_email_domains_allowed()
        dominio_del_email = value.rsplit("@", 1)[-1]
        if dominio_del_email not in dominios:
            dominios_legibles = ", ".join(f"@{d}" for d in dominios)
            raise serializers.ValidationError(
                f"El correo debe ser de alguno de estos dominios: {dominios_legibles}."
            )
        qs = Usuario.objects.filter(email__iexact=value)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ya existe un usuario con ese correo.")
        return value

    def validate_clave_empleado(self, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        value = value.strip().upper()
        qs = Usuario.objects.filter(clave_empleado=value)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ya existe un usuario con esa clave de empleado.")
        return value

    def validate_first_name(self, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("El nombre es obligatorio.")
        return value

    def validate_last_name(self, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("Los apellidos son obligatorios.")
        return value

    def validate_estado(self, value: str) -> str:
        valid = {choice for choice, _ in Usuario.ESTADO_CHOICES}
        if value not in valid:
            raise serializers.ValidationError(
                f"Estado inválido. Valores permitidos: {', '.join(sorted(valid))}."
            )
        return value

    def validate(self, attrs):
        """Reglas cross-field aplicadas SOLO desde la API/pantalla.

        - tipo_usuario es obligatorio al crear (POST) y al editar cuando se
          envía explícitamente vacío (PATCH con valor None/"").
        - El modelo permanece con null=True para que createsuperuser, el admin
          de Django y otros caminos que no pasan por este serializer sigan
          funcionando (ej. el primer superuser instalado con manage.py).
        """
        if not self.partial:
            if not attrs.get("tipo_usuario"):
                raise serializers.ValidationError(
                    {"tipo_usuario": ["El tipo de usuario es obligatorio."]}
                )
        elif "tipo_usuario" in attrs and not attrs.get("tipo_usuario"):
            raise serializers.ValidationError(
                {"tipo_usuario": ["El tipo de usuario es obligatorio."]}
            )
        return attrs
