from rest_framework import serializers

from apps.generales.models import Empresa, Sucursal


class EmpresaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Empresa
        fields = (
            "id",
            "clave",
            "razon_social",
            "nombre_comercial",
            "rfc",
            "email",
            "telefono",
            "calle",
            "numero_ext",
            "numero_int",
            "colonia",
            "codigo_postal",
            "localidad",
            "pais",
            "estado",
            "municipio",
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

    def validate_razon_social(self, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("La razón social es obligatoria.")
        return value

    def validate_rfc(self, value: str) -> str:
        value = (value or "").strip().upper()
        if value and len(value) not in (12, 13):
            raise serializers.ValidationError("El RFC debe tener 12 o 13 caracteres.")
        return value


class SucursalSerializer(serializers.ModelSerializer):
    empresa_clave = serializers.CharField(source="empresa.clave", read_only=True)

    class Meta:
        model = Sucursal
        fields = (
            "id",
            "empresa",
            "empresa_clave",
            "clave",
            "nombre",
            "telefono",
            "calle",
            "numero_ext",
            "numero_int",
            "colonia",
            "codigo_postal",
            "pais",
            "estado",
            "municipio",
            "observaciones",
            "activo",
            "fecha_alta",
            "fecha_modificacion",
        )
        read_only_fields = ("id", "empresa_clave", "fecha_alta", "fecha_modificacion")

    def validate_clave(self, value: str) -> str:
        value = (value or "").strip().upper()
        if len(value) < 2:
            raise serializers.ValidationError("La clave debe tener al menos 2 caracteres.")
        return value

    def validate_nombre(self, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("El nombre es obligatorio.")
        return value

    def validate_empresa(self, value):
        """Un usuario sin privilegio global solo puede crear sucursales de su empresa."""
        request = self.context.get("request")
        if request and not request.user.is_superuser:
            if request.user.empresa_id and value.pk != request.user.empresa_id:
                raise serializers.ValidationError(
                    "No tienes permiso para administrar sucursales de otra empresa."
                )
        return value
