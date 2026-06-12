import json
import re

from django.db import transaction

from rest_framework import serializers

from apps.seguridad.models import (
    BitacoraAcceso,
    BitacoraAccion,
    Menu,
    MenuPrograma,
    Parametro,
    Privilegio,
    PrivilegioPrograma,
    Programa,
    Responsabilidad,
    ResponsabilidadUsuario,
    Subprograma,
)

# ISO 8601 duration: P[nY][nM][nD][T[nH][nM][nS]] con todos los componentes opcionales.
# Debe iniciar con P y, si trae T, al menos un componente de hora/minuto/segundo.
# Acepta P (vacío) técnicamente — descartamos ese caso con la longitud > 1.
_ISO_DURATION_RE = re.compile(r"^P(?:\d+Y)?(?:\d+M)?(?:\d+D)?(?:T(?:\d+H)?(?:\d+M)?(?:\d+S)?)?$")


class ParametroSerializer(serializers.ModelSerializer):
    """Serializer del CRUD Parámetros del sistema."""

    # Declarado explícito para desactivar el UniqueValidator default de DRF.
    # La unicidad se valida en validate_clave después del upper() para que el
    # mensaje sea consistente con la normalización aplicada.
    clave = serializers.CharField(max_length=60)

    class Meta:
        model = Parametro
        fields = (
            "id",
            "clave",
            "nombre",
            "descripcion",
            "valor",
            "tipo_dato",
            "categoria",
            "activo",
            "fecha_alta",
            "fecha_modificacion",
        )
        read_only_fields = ("id", "fecha_alta", "fecha_modificacion")

    def validate_clave(self, value: str) -> str:
        value = (value or "").strip().upper()
        if len(value) < 3:
            raise serializers.ValidationError("La clave debe tener al menos 3 caracteres.")
        qs = Parametro.objects.filter(clave=value)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ya existe un parámetro con esta clave.")
        return value

    def validate_nombre(self, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("El nombre es obligatorio.")
        return value

    def validate_categoria(self, value: str) -> str:
        value = (value or "").strip().lower()
        if not value:
            return "general"
        return value

    def validate(self, attrs: dict) -> dict:
        # Validación cruzada: el formato de `valor` depende de `tipo_dato`.
        # En PATCH parcial, ambos pueden venir o solo uno; combinamos con el
        # estado de la instancia para validar contra el tipo efectivo.
        tipo = attrs.get("tipo_dato") or (
            getattr(self.instance, "tipo_dato", None) if self.instance else None
        )
        valor = attrs.get("valor")
        if valor is None and "valor" not in attrs and self.instance is not None:
            valor = self.instance.valor

        # Blank siempre permitido (modelo declara blank=True); no validamos formato.
        if valor in (None, ""):
            return attrs

        if tipo == "int":
            try:
                int(valor)
            except (TypeError, ValueError):
                raise serializers.ValidationError(
                    {"valor": "El valor debe ser un número entero."}
                ) from None
        elif tipo == "bool":
            if valor not in ("true", "false"):
                raise serializers.ValidationError({"valor": "El valor debe ser 'true' o 'false'."})
        elif tipo == "json":
            try:
                json.loads(valor)
            except (TypeError, ValueError):
                raise serializers.ValidationError(
                    {"valor": "El valor debe ser JSON válido."}
                ) from None
        elif tipo == "duration":
            if not _ISO_DURATION_RE.match(str(valor)) or str(valor) == "P":
                raise serializers.ValidationError(
                    {
                        "valor": "El valor debe ser una duración ISO 8601, "
                        "ej. PT1H30M, P30D, P1Y6M."
                    }
                )
        # tipo == "string" o desconocido: sin validación adicional.

        return attrs


class PrivilegioSerializer(serializers.ModelSerializer):
    """Serializer del CRUD Privilegios."""

    # Declarado explícito para desactivar el UniqueValidator default de DRF.
    # La unicidad se valida en validate_clave después del upper() para que el
    # mensaje sea consistente con la normalización aplicada.
    clave = serializers.CharField(max_length=12)

    class Meta:
        model = Privilegio
        fields = (
            "id",
            "clave",
            "nombre",
            "base",
            "orden",
            "activo",
            "fecha_alta",
            "fecha_modificacion",
        )
        read_only_fields = ("id", "fecha_alta", "fecha_modificacion")

    def validate_clave(self, value: str) -> str:
        value = (value or "").strip().upper()
        if len(value) < 3:
            raise serializers.ValidationError("La clave debe tener al menos 3 caracteres.")
        qs = Privilegio.objects.filter(clave=value)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ya existe un privilegio con esta clave.")
        return value

    def validate_nombre(self, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("El nombre es obligatorio.")
        return value


class ProgramaSerializer(serializers.ModelSerializer):
    """Serializer del CRUD Programas.

    Maneja el modelo Programa más las dos relaciones del slideover:
      - `privilegio_ids` (tab PRIVS): set de Privilegios disponibles para el programa.
      - `subprograma_ids` (tab SUBS): set de Programas hijo (solo si tipo=PROGRAMA).
    Las relaciones se sincronizan en `create`/`update` con upsert por ID.
    """

    clave = serializers.CharField(max_length=25)

    tipo_display = serializers.CharField(source="get_tipo_display", read_only=True)
    privilegios_count = serializers.IntegerField(read_only=True)
    subprogramas_count = serializers.IntegerField(read_only=True)

    privilegio_ids = serializers.ListField(
        child=serializers.IntegerField(),
        write_only=True,
        required=False,
        help_text="IDs de Privilegio disponibles para este Programa.",
    )
    privilegios_asignados = serializers.SerializerMethodField(read_only=True)

    subprograma_ids = serializers.ListField(
        child=serializers.IntegerField(),
        write_only=True,
        required=False,
        help_text="IDs de Programa hijo (Subprograma) asignados a este Programa.",
    )
    subprogramas_asignados = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = Programa
        fields = (
            "id",
            "clave",
            "nombre",
            "descripcion",
            "nombre_modulo",
            "url_name",
            "tipo",
            "tipo_display",
            "activo",
            "privilegio_ids",
            "subprograma_ids",
            "privilegios_asignados",
            "subprogramas_asignados",
            "privilegios_count",
            "subprogramas_count",
            "fecha_alta",
            "fecha_modificacion",
        )
        read_only_fields = (
            "id",
            "tipo_display",
            "privilegios_asignados",
            "subprogramas_asignados",
            "privilegios_count",
            "subprogramas_count",
            "fecha_alta",
            "fecha_modificacion",
        )

    def validate_clave(self, value: str) -> str:
        value = (value or "").strip().upper()
        if len(value) < 3:
            raise serializers.ValidationError("La clave debe tener al menos 3 caracteres.")
        if not re.match(r"^[A-Z][A-Z0-9_]*$", value):
            raise serializers.ValidationError(
                "Solo letras mayúsculas, números y _. Debe empezar con letra."
            )
        qs = Programa.objects.filter(clave=value)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ya existe un programa con esta clave.")
        return value

    def validate_nombre(self, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("El nombre es obligatorio.")
        return value

    def validate_nombre_modulo(self, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("La aplicación es obligatoria.")
        return value

    def validate_url_name(self, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("El URL name es obligatorio.")
        return value

    def validate(self, attrs: dict) -> dict:
        tipo = attrs.get(
            "tipo",
            self.instance.tipo if self.instance is not None else Programa.Tipo.PROGRAMA,
        )
        privilegio_ids = attrs.get("privilegio_ids")
        subprograma_ids = attrs.get("subprograma_ids")

        if tipo == Programa.Tipo.FUNCION and privilegio_ids:
            raise serializers.ValidationError(
                {"privilegio_ids": "Una función no puede tener privilegios asignados."}
            )

        if tipo != Programa.Tipo.PROGRAMA and subprograma_ids:
            raise serializers.ValidationError(
                {
                    "subprograma_ids": "Solo un programa puede tener subprogramas; "
                    "cambia el tipo a PROGRAMA o quita los subprogramas."
                }
            )

        if privilegio_ids is not None:
            existentes = set(
                Privilegio.objects.filter(id__in=privilegio_ids).values_list("id", flat=True)
            )
            faltantes = set(privilegio_ids) - existentes
            if faltantes:
                raise serializers.ValidationError(
                    {"privilegio_ids": f"Privilegios inexistentes: {sorted(faltantes)}."}
                )

        if subprograma_ids:
            hijos = Programa.objects.filter(id__in=subprograma_ids).only("id", "tipo")
            existentes = {p.id: p.tipo for p in hijos}
            faltantes = set(subprograma_ids) - set(existentes)
            if faltantes:
                raise serializers.ValidationError(
                    {"subprograma_ids": f"Programas inexistentes: {sorted(faltantes)}."}
                )
            invalidos = [pid for pid, t in existentes.items() if t == Programa.Tipo.PROGRAMA]
            if invalidos:
                raise serializers.ValidationError(
                    {
                        "subprograma_ids": "Los hijos deben ser subprogramas o funciones, "
                        f"no programas: IDs {sorted(invalidos)}."
                    }
                )
            if self.instance and self.instance.id in subprograma_ids:
                raise serializers.ValidationError(
                    {"subprograma_ids": "Un programa no puede ser hijo de sí mismo."}
                )

        return attrs

    def get_privilegios_asignados(self, obj: Programa) -> list[dict]:
        return [
            {
                "id": pp.privilegio_id,
                "clave": pp.privilegio.clave,
                "nombre": pp.privilegio.nombre,
                "base": pp.privilegio.base,
            }
            for pp in obj.privilegios.select_related("privilegio").filter(activo=True)
        ]

    def get_subprogramas_asignados(self, obj: Programa) -> list[dict]:
        return [
            {
                "id": sp.programa_hijo_id,
                "clave": sp.programa_hijo.clave,
                "nombre": sp.programa_hijo.nombre,
                "tipo": sp.programa_hijo.tipo,
                "tipo_display": sp.programa_hijo.get_tipo_display(),
            }
            for sp in obj.subprogramas.select_related("programa_hijo").filter(activo=True)
        ]

    @transaction.atomic
    def create(self, validated_data: dict) -> Programa:
        privilegio_ids = validated_data.pop("privilegio_ids", None)
        subprograma_ids = validated_data.pop("subprograma_ids", None)
        programa = super().create(validated_data)
        if privilegio_ids is not None:
            self._sync_privilegios(programa, privilegio_ids)
        if subprograma_ids is not None:
            self._sync_subprogramas(programa, subprograma_ids)
        return programa

    @transaction.atomic
    def update(self, instance: Programa, validated_data: dict) -> Programa:
        privilegio_ids = validated_data.pop("privilegio_ids", None)
        subprograma_ids = validated_data.pop("subprograma_ids", None)
        programa = super().update(instance, validated_data)
        if privilegio_ids is not None:
            self._sync_privilegios(programa, privilegio_ids)
        if subprograma_ids is not None:
            self._sync_subprogramas(programa, subprograma_ids)
        return programa

    @staticmethod
    def _sync_privilegios(programa: Programa, privilegio_ids: list[int]) -> None:
        deseados = set(privilegio_ids)
        actuales = {pp.privilegio_id: pp for pp in programa.privilegios.all()}
        for pid, pp in actuales.items():
            if pid not in deseados:
                pp.delete()
        for pid in deseados:
            if pid not in actuales:
                PrivilegioPrograma.objects.create(
                    programa=programa,
                    privilegio_id=pid,
                    activo=True,
                )

    @staticmethod
    def _sync_subprogramas(programa: Programa, subprograma_ids: list[int]) -> None:
        deseados = set(subprograma_ids)
        actuales = {sp.programa_hijo_id: sp for sp in programa.subprogramas.all()}
        for sid, sp in actuales.items():
            if sid not in deseados:
                sp.delete()
        for sid in deseados:
            if sid not in actuales:
                Subprograma.objects.create(
                    programa_padre=programa,
                    programa_hijo_id=sid,
                    activo=True,
                )


class ResponsabilidadSerializer(serializers.ModelSerializer):
    """Serializer del Centro de comando de Responsabilidades — Vista A (lista + alta/edición).

    Expone counts derivados (`menus_count`, `programas_count`, `usuarios_count`)
    consumidos por el grid. Las Vistas B (matriz de privilegios) y C (editor de
    menús) se entregan en hitos separados de la misma épica 1.9.
    """

    nombre = serializers.CharField(max_length=30)

    menus_count = serializers.IntegerField(read_only=True)
    programas_count = serializers.IntegerField(read_only=True)
    usuarios_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Responsabilidad
        fields = (
            "id",
            "nombre",
            "descripcion",
            "orden",
            "icono",
            "activo",
            "menus_count",
            "programas_count",
            "usuarios_count",
            "fecha_alta",
            "fecha_modificacion",
        )
        read_only_fields = (
            "id",
            "menus_count",
            "programas_count",
            "usuarios_count",
            "fecha_alta",
            "fecha_modificacion",
        )

    def validate_nombre(self, value: str) -> str:
        value = (value or "").strip()
        if len(value) < 3:
            raise serializers.ValidationError("El nombre debe tener al menos 3 caracteres.")
        qs = Responsabilidad.objects.filter(nombre__iexact=value)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ya existe una responsabilidad con este nombre.")
        return value

    def validate_orden(self, value: int) -> int:
        if value < 1 or value > 99:
            raise serializers.ValidationError("El orden debe estar entre 1 y 99.")
        qs = Responsabilidad.objects.filter(orden=value)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ya existe una responsabilidad con este orden.")
        return value

    def validate_icono(self, value: str) -> str:
        return (value or "").strip()

    def validate_descripcion(self, value: str) -> str:
        return (value or "").strip()


class MenuSerializer(serializers.ModelSerializer):
    """Serializer del editor de menús — Vista C del Centro de comando (épica 1.9).

    Un Menu pertenece a una Responsabilidad y agrupa Programas (vía MenuPrograma).
    El count `programas_count` cuenta solo los pivotes activos para que el grid
    refleje el estado visible al usuario final.
    """

    nombre = serializers.CharField(max_length=70)
    etiqueta = serializers.CharField(max_length=45)

    programas_count = serializers.IntegerField(read_only=True)
    responsabilidad_nombre = serializers.CharField(source="responsabilidad.nombre", read_only=True)

    class Meta:
        model = Menu
        fields = (
            "id",
            "responsabilidad",
            "responsabilidad_nombre",
            "nombre",
            "etiqueta",
            "icono",
            "orden",
            "activo",
            "programas_count",
            "fecha_alta",
            "fecha_modificacion",
        )
        read_only_fields = (
            "id",
            "responsabilidad_nombre",
            "programas_count",
            "fecha_alta",
            "fecha_modificacion",
        )

    def validate_nombre(self, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("El nombre es obligatorio.")
        return value

    def validate_etiqueta(self, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("La etiqueta es obligatoria.")
        return value

    def validate_icono(self, value: str) -> str:
        return (value or "").strip()

    def validate_orden(self, value: int) -> int:
        if value < 1 or value > 99:
            raise serializers.ValidationError("El orden debe estar entre 1 y 99.")
        return value

    def validate(self, attrs: dict) -> dict:
        # Unicidad (responsabilidad, orden): la constraint del modelo lo enforce
        # a nivel BD, pero validamos antes para devolver mensaje accionable.
        responsabilidad = attrs.get("responsabilidad") or (
            self.instance.responsabilidad if self.instance else None
        )
        orden = attrs.get("orden", self.instance.orden if self.instance else None)
        if responsabilidad is not None and orden is not None:
            qs = Menu.objects.filter(responsabilidad=responsabilidad, orden=orden)
            if self.instance is not None:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    {"orden": "Ya existe un menú con este orden en la responsabilidad."}
                )
        return attrs


class MenuProgramaSerializer(serializers.ModelSerializer):
    """Serializer del pivote MenuPrograma (asignación Programa↔Menu)."""

    etiqueta = serializers.CharField(max_length=45)

    programa_nombre = serializers.CharField(source="programa.nombre", read_only=True)
    programa_clave = serializers.CharField(source="programa.clave", read_only=True)
    programa_tipo = serializers.IntegerField(source="programa.tipo", read_only=True)
    programa_tipo_display = serializers.CharField(
        source="programa.get_tipo_display", read_only=True
    )
    subprogramas_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = MenuPrograma
        fields = (
            "id",
            "menu",
            "programa",
            "programa_nombre",
            "programa_clave",
            "programa_tipo",
            "programa_tipo_display",
            "subprogramas_count",
            "etiqueta",
            "orden",
            "activo",
            "fecha_alta",
            "fecha_modificacion",
        )
        read_only_fields = (
            "id",
            "programa_nombre",
            "programa_clave",
            "programa_tipo",
            "programa_tipo_display",
            "subprogramas_count",
            "fecha_alta",
            "fecha_modificacion",
        )

    def validate_etiqueta(self, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("La etiqueta es obligatoria.")
        return value

    def validate_orden(self, value: int) -> int:
        if value < 1 or value > 99:
            raise serializers.ValidationError("El orden debe estar entre 1 y 99.")
        return value

    def validate_programa(self, value: Programa) -> Programa:
        # Solo se pueden agregar Programas de tipo PROGRAMA al menú.
        # Los subprogramas se heredan a través de la relación Subprograma.
        if value.tipo != Programa.Tipo.PROGRAMA:
            raise serializers.ValidationError(
                "Solo se pueden asignar programas (no subprogramas ni funciones)."
            )
        return value

    def validate(self, attrs: dict) -> dict:
        menu = attrs.get("menu") or (self.instance.menu if self.instance else None)
        programa = attrs.get("programa") or (self.instance.programa if self.instance else None)
        orden = attrs.get("orden", self.instance.orden if self.instance else None)

        # Regla: un Programa solo puede estar asignado a UN Menú en todo el
        # sistema. Si ya está en algún otro pivote (de cualquier responsabilidad),
        # se rechaza con mensaje accionable apuntando al menú actual.
        if programa is not None:
            qs_dup = MenuPrograma.objects.filter(programa=programa).select_related(
                "menu", "menu__responsabilidad"
            )
            if self.instance is not None:
                qs_dup = qs_dup.exclude(pk=self.instance.pk)
            existente = qs_dup.first()
            if existente is not None:
                raise serializers.ValidationError(
                    {
                        "programa": (
                            f"Este programa ya está asignado al menú "
                            f"'{existente.menu.etiqueta}' de la responsabilidad "
                            f"'{existente.menu.responsabilidad.nombre}'. "
                            "Quítalo primero de ahí para asignarlo aquí."
                        )
                    }
                )

        # Unicidad (menu, orden).
        if menu is not None and orden is not None:
            qs_orden = MenuPrograma.objects.filter(menu=menu, orden=orden)
            if self.instance is not None:
                qs_orden = qs_orden.exclude(pk=self.instance.pk)
            if qs_orden.exists():
                raise serializers.ValidationError(
                    {"orden": "Ya existe un programa con este orden en el menú."}
                )
        return attrs


class ResponsabilidadUsuarioSerializer(serializers.ModelSerializer):
    """Serializer del pivote ResponsabilidadUsuario — Vista B del Centro de comando.

    Expone datos básicos del usuario (nombre, email) y `privilegios_count` para
    el grid del aside izquierdo. El retrieve enriquece con `privilegios_activos`
    (lista de pares programa_id/clave) para pintar la matriz; el list lo omite
    por performance, controlado con el flag `include_privilegios_activos` que
    el viewset setea en context según la acción.
    """

    usuario_nombre = serializers.SerializerMethodField(read_only=True)
    usuario_email = serializers.CharField(source="usuario.email", read_only=True)
    usuario_username = serializers.CharField(source="usuario.username", read_only=True)
    responsabilidad_nombre = serializers.CharField(source="responsabilidad.nombre", read_only=True)

    privilegios_count = serializers.IntegerField(read_only=True)
    privilegios_activos = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = ResponsabilidadUsuario
        fields = (
            "id",
            "responsabilidad",
            "responsabilidad_nombre",
            "usuario",
            "usuario_username",
            "usuario_nombre",
            "usuario_email",
            "privilegios_count",
            "privilegios_activos",
            "fecha_alta",
            "fecha_modificacion",
        )
        read_only_fields = (
            "id",
            "responsabilidad_nombre",
            "usuario_username",
            "usuario_nombre",
            "usuario_email",
            "privilegios_count",
            "privilegios_activos",
            "fecha_alta",
            "fecha_modificacion",
        )

    def get_usuario_nombre(self, obj: ResponsabilidadUsuario) -> str:
        u = obj.usuario
        nombre = (u.get_full_name() or "").strip()
        return nombre or u.username

    def get_privilegios_activos(self, obj: ResponsabilidadUsuario) -> list[dict]:
        """Pares (programa_id, privilegio_clave) activos para pintar la matriz.

        Solo se llena cuando el viewset pasa `include_privilegios_activos=True`
        en el serializer context — típicamente en `retrieve`, no en `list`.
        """
        if not self.context.get("include_privilegios_activos"):
            return []
        qs = obj.privilegios.select_related(
            "privilegio_programa__programa",
            "privilegio_programa__privilegio",
        )
        return [
            {
                "privilegio_programa_id": rup.privilegio_programa_id,
                "programa_id": rup.privilegio_programa.programa_id,
                "privilegio_clave": rup.privilegio_programa.privilegio.clave,
            }
            for rup in qs
        ]

    def validate(self, attrs: dict) -> dict:
        # Unicidad (usuario, responsabilidad) — la constraint del modelo la
        # enforce a nivel BD; validamos antes para devolver mensaje accionable.
        usuario = attrs.get("usuario") or (self.instance.usuario if self.instance else None)
        responsabilidad = attrs.get("responsabilidad") or (
            self.instance.responsabilidad if self.instance else None
        )
        if usuario is not None and responsabilidad is not None:
            qs = ResponsabilidadUsuario.objects.filter(
                usuario=usuario, responsabilidad=responsabilidad
            )
            if self.instance is not None:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    {"usuario": "Este usuario ya está asignado a la responsabilidad."}
                )
        return attrs


# ---------------------------------------------------------------------------
# Bitácoras (read-only)
# ---------------------------------------------------------------------------


class BitacoraAccesoSerializer(serializers.ModelSerializer):
    """Serializer read-only para Viewer Bitácora Acceso (épica 1.38)."""

    tipo_display = serializers.CharField(source="get_tipo_display", read_only=True)
    usuario_username = serializers.CharField(source="usuario.username", read_only=True, default="")
    usuario_nombre = serializers.SerializerMethodField()

    class Meta:
        model = BitacoraAcceso
        fields = (
            "id",
            "fecha_hora",
            "tipo",
            "tipo_display",
            "usuario",
            "usuario_username",
            "usuario_nombre",
            "username_intentado",
            "ip",
            "session_key",
            "user_agent",
            "motivo",
        )
        read_only_fields = fields

    def get_usuario_nombre(self, obj):
        if not obj.usuario_id:
            return ""
        partes = [obj.usuario.first_name, obj.usuario.last_name]
        return " ".join(p for p in partes if p).strip() or obj.usuario.username


class BitacoraAccionSerializer(serializers.ModelSerializer):
    """Serializer read-only para Viewer Bitácora Acción (épica 1.39).

    En `list` se omiten `datos_antes` y `datos_despues` (campos JSON
    potencialmente grandes); en `retrieve` se incluyen completos.
    """

    accion_display = serializers.CharField(source="get_accion_display", read_only=True)
    usuario_username = serializers.CharField(source="usuario.username", read_only=True)
    usuario_nombre = serializers.SerializerMethodField()
    programa_clave = serializers.CharField(source="programa.clave", read_only=True)
    programa_nombre = serializers.CharField(source="programa.nombre", read_only=True)
    subprograma_clave = serializers.CharField(
        source="subprograma.clave", read_only=True, default=""
    )
    privilegio_clave = serializers.CharField(source="privilegio.clave", read_only=True, default="")

    class Meta:
        model = BitacoraAccion
        fields = (
            "id",
            "fecha_hora",
            "usuario",
            "usuario_username",
            "usuario_nombre",
            "programa",
            "programa_clave",
            "programa_nombre",
            "subprograma",
            "subprograma_clave",
            "privilegio",
            "privilegio_clave",
            "accion",
            "accion_display",
            "tabla_afectada",
            "registro_id",
            "descripcion",
            "ip",
            "session_key",
        )
        read_only_fields = fields

    def get_usuario_nombre(self, obj):
        partes = [obj.usuario.first_name, obj.usuario.last_name]
        return " ".join(p for p in partes if p).strip() or obj.usuario.username


class BitacoraAccionDetailSerializer(BitacoraAccionSerializer):
    """Serializer de retrieve con el diff JSON completo."""

    class Meta(BitacoraAccionSerializer.Meta):
        fields = BitacoraAccionSerializer.Meta.fields + (
            "datos_antes",
            "datos_despues",
        )
        read_only_fields = fields
