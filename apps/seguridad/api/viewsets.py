import io
import logging
from collections import defaultdict
from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.contrib.sessions.backends.cache import SessionStore
from django.core.cache import cache
from django.db.models import Count, Q
from django.http import Http404, HttpResponse
from django.template.loader import render_to_string
from django.utils import timezone

from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.seguridad.api.serializers import (
    BitacoraAccesoSerializer,
    BitacoraAccionDetailSerializer,
    BitacoraAccionSerializer,
    MenuProgramaSerializer,
    MenuSerializer,
    ParametroSerializer,
    PrivilegioSerializer,
    ProgramaSerializer,
    ResponsabilidadSerializer,
    ResponsabilidadUsuarioSerializer,
)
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
    ResponsabilidadUsuarioPrivilegio,
)
from apps.seguridad.permissions import PrivilegioPorAccion

logger = logging.getLogger(__name__)


class ParametroViewSet(viewsets.ModelViewSet):
    """CRUD JSON para Parámetros del sistema.

    Filtros disponibles:
      - ?activo=true|false
      - ?tipo_dato=string|int|bool|json|duration
      - ?categoria=<texto>
      - ?search=<texto> (busca en clave, nombre, descripcion)
      - ?ordering=clave|-clave|categoria|-categoria|fecha_modificacion
    """

    queryset = Parametro.objects.all()
    serializer_class = ParametroSerializer
    permission_classes = [PrivilegioPorAccion]
    programa_clave = "SEG_PARAMETROS_LIST"
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["activo", "tipo_dato", "categoria"]
    search_fields = ["clave", "nombre", "descripcion"]
    ordering_fields = ["clave", "nombre", "categoria", "tipo_dato", "fecha_modificacion"]
    ordering = ["categoria", "clave"]


class PrivilegioViewSet(viewsets.ModelViewSet):
    """CRUD JSON para Privilegios.

    Filtros disponibles:
      - ?activo=true|false
      - ?base=true|false
      - ?search=<texto> (busca en clave y nombre)
      - ?ordering=clave|-clave|nombre|-nombre|orden|-orden|fecha_modificacion
    """

    queryset = Privilegio.objects.all()
    serializer_class = PrivilegioSerializer
    permission_classes = [PrivilegioPorAccion]
    programa_clave = "SEG_PRIVILEGIOS_LIST"
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["activo", "base"]
    search_fields = ["clave", "nombre"]
    ordering_fields = ["clave", "nombre", "base", "orden", "fecha_modificacion"]
    ordering = ["-base", "orden", "clave"]


class ProgramaViewSet(viewsets.ModelViewSet):
    """CRUD JSON para Programas (catálogo + tabs PRIVS y SUBS).

    Filtros disponibles:
      - ?activo=true|false
      - ?tipo=0|1|2  (PROGRAMA / SUBPROGRAMA / FUNCION)
      - ?nombre_modulo=<texto>  (aplicación: seguridad, generales, operaciones, ...)
      - ?search=<texto>  (busca en clave, nombre, descripción, nombre_modulo, url_name)
      - ?ordering=clave|-clave|nombre|-nombre|tipo|-tipo|nombre_modulo|-nombre_modulo|fecha_modificacion
    """

    serializer_class = ProgramaSerializer
    permission_classes = [PrivilegioPorAccion]
    programa_clave = "SEG_PROGRAMAS_LIST"
    privilegio_por_accion_extra = {
        "priv_usages": "CONS",
    }
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["activo", "tipo", "nombre_modulo"]
    search_fields = ["clave", "nombre", "descripcion", "nombre_modulo", "url_name"]
    ordering_fields = [
        "clave",
        "nombre",
        "tipo",
        "nombre_modulo",
        "url_name",
        "fecha_modificacion",
    ]
    ordering = ["clave"]

    def get_queryset(self):
        return Programa.objects.annotate(
            privilegios_count=Count(
                "privilegios", filter=Q(privilegios__activo=True), distinct=True
            ),
            subprogramas_count=Count(
                "subprogramas", filter=Q(subprogramas__activo=True), distinct=True
            ),
        )

    @action(detail=True, methods=["get"], url_path="priv-usages")
    def priv_usages(self, request, pk=None):
        """Consulta cuántos usuarios tienen asignado un PrivilegioPrograma.

        Útil para que la UI valide si un privilegio se puede quitar del programa
        sin violar la PROTECT de `ResponsabilidadUsuarioPrivilegio.privilegio_programa`.

        Query params:
          - privilegio_id (int, requerido): ID del Privilegio sobre este Programa.

        Respuesta:
          {
            "count": <int>,
            "sample": [{"usuario": "...", "responsabilidad": "..."}, ...max 5]
          }

        Si no existe PrivilegioPrograma para (programa, privilegio), retorna count=0.
        """
        raw = request.query_params.get("privilegio_id")
        try:
            priv_id = int(raw) if raw is not None else 0
        except (TypeError, ValueError):
            return Response({"detail": "privilegio_id inválido."}, status=400)
        if priv_id <= 0:
            return Response({"detail": "privilegio_id es requerido."}, status=400)

        programa = self.get_object()
        pp = PrivilegioPrograma.objects.filter(programa=programa, privilegio_id=priv_id).first()
        if pp is None:
            return Response({"count": 0, "sample": []})

        qs = ResponsabilidadUsuarioPrivilegio.objects.filter(privilegio_programa=pp).select_related(
            "responsabilidad_usuario__usuario",
            "responsabilidad_usuario__responsabilidad",
        )
        count = qs.count()
        sample = [
            {
                "usuario": str(rup.responsabilidad_usuario.usuario),
                "responsabilidad": rup.responsabilidad_usuario.responsabilidad.nombre,
            }
            for rup in qs[:5]
        ]
        return Response({"count": count, "sample": sample})


class ResponsabilidadViewSet(viewsets.ModelViewSet):
    """CRUD JSON para Responsabilidades — Vista A del Centro de comando (épica 1.9).

    Maneja sólo los datos básicos de la entidad (nombre, descripción, orden,
    icono, activo) y expone counts derivados (menus_count, programas_count,
    usuarios_count) para el grid. Las relaciones de menús, programas y usuarios
    se administran desde las Vistas B y C (centro de comando y editor de menús),
    entregadas en hitos posteriores de la misma épica.

    Filtros disponibles:
      - ?activo=true|false
      - ?search=<texto> (busca en nombre, descripción)
      - ?ordering=orden|-orden|nombre|-nombre|fecha_modificacion
    """

    serializer_class = ResponsabilidadSerializer
    permission_classes = [PrivilegioPorAccion]
    programa_clave = "SEG_RESPONSABILIDAD_LIST"
    privilegio_por_accion_extra = {
        "matriz_estructura": "CONS",
    }
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["activo"]
    search_fields = ["nombre", "descripcion"]
    ordering_fields = ["orden", "nombre", "activo", "fecha_modificacion"]
    ordering = ["orden"]

    def get_queryset(self):
        return Responsabilidad.objects.annotate(
            menus_count=Count("menus", filter=Q(menus__activo=True), distinct=True),
            programas_count=Count(
                "menus__programas",
                filter=Q(menus__activo=True, menus__programas__activo=True),
                distinct=True,
            ),
            usuarios_count=Count("usuarios", distinct=True),
        )

    def perform_destroy(self, instance: Responsabilidad) -> None:
        """Bloquea el borrado si la Responsabilidad tiene datos asociados.

        Política conservadora: solo se permite eliminar Responsabilidades
        completamente vacías (sin usuarios, sin menús y sin programas).
        El admin debe vaciarla manualmente antes — quitar programas en la
        Vista C, eliminar menús, y remover usuarios en la Vista B — para
        evitar pérdidas accidentales en cascada.
        """
        usuarios_count = instance.usuarios.count()
        menus_count = Menu.objects.filter(responsabilidad=instance).count()
        programas_count = MenuPrograma.objects.filter(menu__responsabilidad=instance).count()

        partes = []
        if usuarios_count > 0:
            partes.append(
                f"{usuarios_count} " f"{'usuario' if usuarios_count == 1 else 'usuarios'}"
            )
        if menus_count > 0:
            partes.append(f"{menus_count} {'menú' if menus_count == 1 else 'menús'}")
        if programas_count > 0:
            partes.append(
                f"{programas_count} "
                f"{'programa asignado' if programas_count == 1 else 'programas asignados'}"
            )

        if partes:
            detalle = (
                " y ".join(partes)
                if len(partes) <= 2
                else ", ".join(partes[:-1]) + " y " + partes[-1]
            )
            raise serializers.ValidationError(
                {
                    "detail": (
                        f'No se puede eliminar "{instance.nombre}": tiene {detalle}. '
                        "Quita primero todo el contenido y vuelve a intentarlo."
                    )
                }
            )
        instance.delete()

    @action(detail=True, methods=["get"], url_path="matriz-estructura")
    def matriz_estructura(self, request, pk=None):
        """Devuelve toda la estructura de la matriz de privilegios (Vista B).

        Una sola request entrega:
        - Menús activos de la responsabilidad
        - Programas asignados a cada menú (vía MenuPrograma)
        - Privilegios disponibles para cada programa (vía PrivilegioPrograma)
        - Subprogramas de cada programa (vía Subprograma)

        El frontend usa esta estructura para pintar la matriz Programa x Privilegio
        agrupada por Menu. Los privilegios activos del usuario seleccionado se
        obtienen aparte en `GET /responsabilidad-usuarios/<id>/`.
        """
        responsabilidad = self.get_object()

        menus_qs = (
            Menu.objects.filter(responsabilidad=responsabilidad, activo=True)
            .order_by("orden")
            .prefetch_related(
                "programas__programa__privilegios__privilegio",
                "programas__programa__subprogramas__programa_hijo",
            )
        )

        def _privs_disponibles(programa: Programa) -> list[dict]:
            return [
                {
                    "id": pp.id,
                    "privilegio_id": pp.privilegio_id,
                    "clave": pp.privilegio.clave,
                    "nombre": pp.privilegio.nombre,
                    "base": pp.privilegio.base,
                }
                for pp in programa.privilegios.all()
                if pp.activo and pp.privilegio.activo
            ]

        def _subprogramas(programa: Programa) -> list[dict]:
            out = []
            for sp in programa.subprogramas.all():
                if not sp.activo or not sp.programa_hijo.activo:
                    continue
                hijo = sp.programa_hijo
                out.append(
                    {
                        "id": hijo.id,
                        "clave": hijo.clave,
                        "nombre": hijo.nombre,
                        "tipo": hijo.tipo,
                        "privilegios_disponibles": _privs_disponibles(hijo),
                    }
                )
            return out

        menus = []
        for menu in menus_qs:
            programas = []
            for mp in menu.programas.all().order_by("orden"):
                if not mp.activo or not mp.programa.activo:
                    continue
                prog = mp.programa
                programas.append(
                    {
                        "id": prog.id,
                        "menu_programa_id": mp.id,
                        "clave": prog.clave,
                        "nombre": prog.nombre,
                        "etiqueta": mp.etiqueta,
                        "tipo": prog.tipo,
                        "orden": mp.orden,
                        "privilegios_disponibles": _privs_disponibles(prog),
                        "subprogramas": _subprogramas(prog),
                    }
                )
            menus.append(
                {
                    "id": menu.id,
                    "nombre": menu.nombre,
                    "etiqueta": menu.etiqueta,
                    "icono": menu.icono,
                    "orden": menu.orden,
                    "programas": programas,
                }
            )

        return Response(
            {
                "responsabilidad": {
                    "id": responsabilidad.id,
                    "nombre": responsabilidad.nombre,
                    "icono": responsabilidad.icono,
                },
                "menus": menus,
            }
        )


class MenuViewSet(viewsets.ModelViewSet):
    """CRUD JSON para Menús de una Responsabilidad — Vista C (épica 1.9).

    Filtros disponibles:
      - ?responsabilidad=<id>  (filtra a un módulo)
      - ?activo=true|false
      - ?search=<texto>  (busca en nombre, etiqueta)
      - ?ordering=orden|-orden|nombre|etiqueta|fecha_modificacion
    """

    serializer_class = MenuSerializer
    permission_classes = [PrivilegioPorAccion]
    # Vista C navega bajo el mismo Programa que Vista A (Responsabilidades).
    programa_clave = "SEG_RESPONSABILIDAD_LIST"
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["responsabilidad", "activo"]
    search_fields = ["nombre", "etiqueta"]
    ordering_fields = ["orden", "nombre", "etiqueta", "fecha_modificacion"]
    ordering = ["orden"]

    def get_queryset(self):
        return Menu.objects.select_related("responsabilidad").annotate(
            programas_count=Count("programas", filter=Q(programas__activo=True), distinct=True),
        )

    def perform_destroy(self, instance: Menu) -> None:
        """Borra el menú y sus pivotes MenuPrograma en cascada manual.

        El modelo declara `on_delete=PROTECT` en MenuPrograma.menu, así que la
        cascada de Django no aplica. El prototipo asume que al borrar el menú
        se borran sus pivotes (los privilegios de usuarios sobre los Programas
        afectados quedan en BD; el Programa simplemente deja de verse en el
        sidebar al no estar en ningún menú).
        """
        MenuPrograma.objects.filter(menu=instance).delete()
        instance.delete()


class MenuProgramaViewSet(viewsets.ModelViewSet):
    """Pivote MenuPrograma — asignación de Programas a un Menú (Vista C).

    Filtros disponibles:
      - ?menu=<id>
      - ?activo=true|false
      - ?ordering=orden|-orden|fecha_modificacion

    Acción extra:
      - POST /reordenar/  con body { "ordering": [{"id": N, "orden": M}, ...] }
        Permite reordenar todos los programas de un menú en una sola request.
    """

    serializer_class = MenuProgramaSerializer
    permission_classes = [PrivilegioPorAccion]
    programa_clave = "SEG_RESPONSABILIDAD_LIST"
    privilegio_por_accion_extra = {
        "reordenar": "MOD",
    }
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ["menu", "activo"]
    ordering_fields = ["orden", "fecha_modificacion"]
    ordering = ["orden"]

    def get_queryset(self):
        # Anotación de subprogramas_count para mostrar en la tabla cuántos
        # subprogramas hereda el Programa asignado (vía Subprograma).
        return MenuPrograma.objects.select_related("programa", "menu").annotate(
            subprogramas_count=Count(
                "programa__subprogramas",
                filter=Q(programa__subprogramas__activo=True),
                distinct=True,
            ),
        )

    @action(detail=False, methods=["post"], url_path="reordenar")
    def reordenar(self, request):
        """Reordena los pivotes de un menú en una sola transacción.

        Body esperado:
          { "ordering": [{"id": <menuprograma_id>, "orden": <nuevo_orden>}, ...] }

        Aplica los nuevos órdenes en dos pasos para evitar colisiones con la
        constraint (menu, orden) UNIQUE: primero negativos, luego finales.
        """
        from django.db import transaction as db_tx

        items = request.data.get("ordering")
        if not isinstance(items, list) or not items:
            return Response({"detail": "ordering debe ser una lista no vacía."}, status=400)

        ids = []
        nuevos = {}
        for it in items:
            try:
                pk = int(it["id"])
                nuevo = int(it["orden"])
            except (KeyError, TypeError, ValueError):
                return Response(
                    {"detail": "Cada item debe tener 'id' y 'orden' enteros."}, status=400
                )
            if nuevo < 1 or nuevo > 99:
                return Response(
                    {"detail": f"Orden fuera de rango (1-99) para id={pk}."}, status=400
                )
            ids.append(pk)
            nuevos[pk] = nuevo

        pivotes = list(MenuPrograma.objects.filter(id__in=ids))
        if len(pivotes) != len(ids):
            return Response({"detail": "Alguno de los pivotes no existe."}, status=404)

        # Todos deben pertenecer al mismo menú.
        menus = {p.menu_id for p in pivotes}
        if len(menus) > 1:
            return Response(
                {"detail": "Todos los pivotes deben pertenecer al mismo menú."},
                status=400,
            )

        with db_tx.atomic():
            # Paso 1: mover a órdenes negativos temporales para evitar choques.
            for idx, p in enumerate(pivotes, start=1):
                p.orden = -idx
                p.save(update_fields=["orden"])
            # Paso 2: aplicar los nuevos órdenes finales.
            for p in pivotes:
                p.orden = nuevos[p.id]
                p.save(update_fields=["orden"])

        return Response({"ok": True, "count": len(pivotes)})


class ResponsabilidadUsuarioViewSet(viewsets.ModelViewSet):
    """Pivote ResponsabilidadUsuario — Vista B del Centro de comando (épica 1.9).

    Filtros disponibles:
      - ?responsabilidad=<id>  (filtra usuarios asignados a una Responsabilidad)
      - ?search=<texto>  (busca en username, first_name, last_name, email)
      - ?ordering=usuario__username|usuario__last_name|fecha_modificacion

    Acciones extra:
      - POST /{id}/set-privilegios/  con body { "privilegio_programa_ids": [..] }
        Reemplaza la matriz completa de privilegios del usuario en una transacción.
      - POST /{id}/copiar-de/  con body { "source_responsabilidad_usuario_id": N }
        Replica los privilegios del source sobre el target (mismo responsabilidad).

    Cascada al destroy: borra automáticamente ResponsabilidadUsuarioPrivilegio del
    pivote (FK PROTECT a nivel modelo, manejado aquí).
    """

    serializer_class = ResponsabilidadUsuarioSerializer
    permission_classes = [PrivilegioPorAccion]
    programa_clave = "SEG_RESPONSABILIDAD_LIST"
    privilegio_por_accion_extra = {
        "set_privilegios": "MOD",
        "copiar_de": "MOD",
    }
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["responsabilidad", "usuario"]
    search_fields = [
        "usuario__username",
        "usuario__first_name",
        "usuario__last_name",
        "usuario__email",
    ]
    ordering_fields = [
        "usuario__username",
        "usuario__last_name",
        "usuario__email",
        "fecha_modificacion",
    ]
    ordering = ["usuario__last_name", "usuario__first_name"]

    def get_queryset(self):
        return ResponsabilidadUsuario.objects.select_related("usuario", "responsabilidad").annotate(
            privilegios_count=Count("privilegios", distinct=True)
        )

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        # Solo el retrieve expone privilegios_activos (para pintar la matriz);
        # el list lo omite para no traer N+1 datos pesados en cada fila.
        if getattr(self, "action", None) == "retrieve":
            ctx["include_privilegios_activos"] = True
        return ctx

    def perform_destroy(self, instance: ResponsabilidadUsuario) -> None:
        """Borra el pivote y sus ResponsabilidadUsuarioPrivilegio en cascada manual.

        El modelo declara `on_delete=PROTECT` en ResponsabilidadUsuarioPrivilegio,
        así que la cascada de Django no aplica. Política confirmada con la
        usuaria: cascada automática (el usuario sigue existiendo en el sistema).
        """
        ResponsabilidadUsuarioPrivilegio.objects.filter(responsabilidad_usuario=instance).delete()
        instance.delete()

    @action(detail=True, methods=["post"], url_path="set-privilegios")
    def set_privilegios(self, request, pk=None):
        """Reemplaza la matriz completa de privilegios del usuario.

        Body esperado:
            { "privilegio_programa_ids": [12, 15, 18, ...] }

        Validaciones:
        - Todos los IDs deben existir como PrivilegioPrograma activos.
        - Todos los PrivilegioPrograma deben pertenecer a programas asignados a
          algún menú de la misma responsabilidad del pivote (sin esto, un admin
          podría asignar privilegios sobre programas que no se ven en el sidebar).

        Operación atómica: si algo falla, no se persiste nada.
        """
        from django.db import transaction as db_tx

        instance = self.get_object()
        ids_raw = request.data.get("privilegio_programa_ids")
        if not isinstance(ids_raw, list):
            return Response({"detail": "privilegio_programa_ids debe ser una lista."}, status=400)

        try:
            deseados = {int(x) for x in ids_raw}
        except (TypeError, ValueError):
            return Response(
                {"detail": "privilegio_programa_ids debe contener enteros."}, status=400
            )

        # Validar que todos los PrivilegioPrograma existen y son válidos para
        # la responsabilidad (vía MenuPrograma).
        if deseados:
            validos_qs = PrivilegioPrograma.objects.filter(
                id__in=deseados,
                activo=True,
                privilegio__activo=True,
                programa__activo=True,
                programa__menus__menu__responsabilidad=instance.responsabilidad,
                programa__menus__activo=True,
                programa__menus__menu__activo=True,
            ).values_list("id", flat=True)
            validos = set(validos_qs)
            invalidos = deseados - validos
            if invalidos:
                return Response(
                    {
                        "detail": (
                            "Algunos privilegios no son válidos para esta responsabilidad: "
                            f"{sorted(invalidos)}."
                        )
                    },
                    status=400,
                )

        with db_tx.atomic():
            actuales = {
                rup.privilegio_programa_id: rup
                for rup in ResponsabilidadUsuarioPrivilegio.objects.filter(
                    responsabilidad_usuario=instance
                )
            }
            # Borrar los que sobran.
            sobran = set(actuales.keys()) - deseados
            if sobran:
                ResponsabilidadUsuarioPrivilegio.objects.filter(
                    responsabilidad_usuario=instance,
                    privilegio_programa_id__in=sobran,
                ).delete()
            # Crear los que faltan.
            faltan = deseados - set(actuales.keys())
            for pp_id in faltan:
                ResponsabilidadUsuarioPrivilegio.objects.create(
                    responsabilidad_usuario=instance,
                    privilegio_programa_id=pp_id,
                )

        return Response({"ok": True, "count": len(deseados)})

    @action(detail=True, methods=["post"], url_path="copiar-de")
    def copiar_de(self, request, pk=None):
        """Reemplaza los privilegios del target con los del source.

        Body esperado:
            { "source_responsabilidad_usuario_id": <id> }

        Restricción: ambos pivotes deben pertenecer a la misma responsabilidad
        (los privilegios solo aplican a los programas de esa responsabilidad).
        """
        from django.db import transaction as db_tx

        target = self.get_object()
        source_id_raw = request.data.get("source_responsabilidad_usuario_id")
        try:
            source_id = int(source_id_raw)
        except (TypeError, ValueError):
            return Response(
                {"detail": "source_responsabilidad_usuario_id es requerido."}, status=400
            )

        if source_id == target.id:
            return Response(
                {"detail": "No se puede copiar privilegios del mismo usuario."},
                status=400,
            )

        try:
            source = ResponsabilidadUsuario.objects.get(id=source_id)
        except ResponsabilidadUsuario.DoesNotExist:
            return Response({"detail": "El usuario origen no existe."}, status=404)

        if source.responsabilidad_id != target.responsabilidad_id:
            return Response(
                {
                    "detail": (
                        "Solo se pueden copiar privilegios entre usuarios de la "
                        "misma responsabilidad."
                    )
                },
                status=400,
            )

        source_ids = list(
            ResponsabilidadUsuarioPrivilegio.objects.filter(
                responsabilidad_usuario=source
            ).values_list("privilegio_programa_id", flat=True)
        )

        with db_tx.atomic():
            ResponsabilidadUsuarioPrivilegio.objects.filter(responsabilidad_usuario=target).delete()
            for pp_id in source_ids:
                ResponsabilidadUsuarioPrivilegio.objects.create(
                    responsabilidad_usuario=target,
                    privilegio_programa_id=pp_id,
                )

        return Response({"ok": True, "count": len(source_ids)})


class AccesosUsuarioViewSet(viewsets.ViewSet):
    """Reporte consolidado read-only de accesos por usuario — épica 1.42.

    Endpoints:
      - GET /accesos-usuario/<usuario_id>/         → JSON con árbol completo
      - GET /accesos-usuario/<usuario_id>/pdf/     → PDF imprimible (WeasyPrint)
      - GET /accesos-usuario/<usuario_id>/xlsx/    → XLSX con privilegios asignados

    El JSON devuelve toda la huella de permisos del usuario en una sola request:
    sus responsabilidades, los menús de cada una, los programas de cada menú
    (con subprogramas) y, por cada programa, la lista completa de privilegios
    disponibles marcando `activo: true|false` según si el usuario lo tiene.

    Las acciones pdf/xlsx requieren privilegio EXP (Exportar) — consistente con
    el resto de exports del sistema.

    Filtros para la pantalla:
      - La lista de usuarios del aside se carga aparte desde
        /api/accounts/usuarios/ (no se duplica aquí).
    """

    permission_classes = [PrivilegioPorAccion]
    programa_clave = "SEG_ACCESOS_USUARIO_LIST"
    privilegio_por_accion_extra = {
        "pdf": "EXP",
        "xlsx": "EXP",
    }

    # Orden canónico para columnas de privilegio (mismo que la UI).
    PRIV_ORDER = [
        "CONS",
        "ALTA",
        "MOD",
        "MODIF",
        "DEL",
        "BORRAR",
        "IMP",
        "IMPRE",
        "EXP",
        "IMPORT",
        "AUTO",
        "AUTORIZAR",
    ]

    def retrieve(self, request, pk=None):
        data = self._collect_data(pk)
        return Response(data)

    @action(detail=True, methods=["get"], url_path="pdf")
    def pdf(self, request, pk=None):
        """Genera PDF imprimible del reporte de accesos del usuario.

        Usa WeasyPrint para renderizar `templates/seguridad/accesos_usuario/pdf.html`.
        El template precalcula columnas por menú (unión de claves de privilegio)
        para no llevar lógica de sets a Django template.
        """
        from weasyprint import HTML  # import diferido para no penalizar arranque

        data = self._collect_data(pk)
        ctx = self._build_pdf_context(data)
        html_str = render_to_string("seguridad/accesos_usuario/pdf.html", ctx)
        pdf_bytes = HTML(string=html_str).write_pdf()

        filename = self._safe_filename(data["usuario"]["username"], "pdf")
        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response

    @action(detail=True, methods=["get"], url_path="xlsx")
    def xlsx(self, request, pk=None):
        """Genera XLSX con los privilegios asignados al usuario (tabla plana).

        Hoja 1 "Resumen": datos del usuario + counts.
        Hoja 2 "Privilegios asignados": una fila por privilegio activo
        (responsabilidad / menú / programa / privilegio).
        """
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill

        data = self._collect_data(pk)
        wb = Workbook()

        # ---- Hoja 1: Resumen ----
        ws1 = wb.active
        ws1.title = "Resumen"
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill("solid", fgColor="CC0000")
        label_font = Font(bold=True)

        u = data["usuario"]
        c = data["counts"]
        fecha = timezone.localtime().strftime("%d/%m/%Y %H:%M")

        ws1["A1"] = "Accesos del usuario"
        ws1["A1"].font = Font(bold=True, size=14, color="CC0000")
        ws1.merge_cells("A1:B1")

        ws1["A3"] = "Usuario"
        ws1["A3"].font = label_font
        ws1["B3"] = u["nombre"]
        ws1["A4"] = "Nombre de usuario"
        ws1["A4"].font = label_font
        ws1["B4"] = u["username"]
        ws1["A5"] = "Correo"
        ws1["A5"].font = label_font
        ws1["B5"] = u["email"] or "—"
        ws1["A6"] = "Estado"
        ws1["A6"].font = label_font
        ws1["B6"] = u["estado_display"] or u["estado"] or "—"
        ws1["A7"] = "Generado"
        ws1["A7"].font = label_font
        ws1["B7"] = fecha

        ws1["A9"] = "Responsabilidades"
        ws1["A9"].font = label_font
        ws1["B9"] = c["responsabilidades"]
        ws1["A10"] = "Programas"
        ws1["A10"].font = label_font
        ws1["B10"] = c["programas"]
        ws1["A11"] = "Privilegios asignados"
        ws1["A11"].font = label_font
        ws1["B11"] = c["privilegios"]

        ws1.column_dimensions["A"].width = 24
        ws1.column_dimensions["B"].width = 40

        # ---- Hoja 2: Privilegios asignados (tabla plana) ----
        ws2 = wb.create_sheet("Privilegios asignados")
        headers = [
            "Responsabilidad",
            "Orden",
            "Menú",
            "Programa (clave)",
            "Programa (nombre)",
            "Tipo",
            "Privilegio (clave)",
            "Privilegio (nombre)",
        ]
        for col_idx, h in enumerate(headers, start=1):
            cell = ws2.cell(row=1, column=col_idx, value=h)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center")

        widths = [22, 8, 24, 22, 30, 14, 20, 22]
        for i, w in enumerate(widths, start=1):
            ws2.column_dimensions[ws2.cell(row=1, column=i).column_letter].width = w

        ws2.freeze_panes = "A2"

        row_idx = 2
        for resp in data["responsabilidades"]:
            for menu in resp["menus"]:
                for prog in menu["programas"]:
                    row_idx = self._write_xlsx_program_rows(ws2, row_idx, resp, menu, prog)
                    for sub in prog["subprogramas"]:
                        row_idx = self._write_xlsx_program_rows(ws2, row_idx, resp, menu, sub)

        if row_idx == 2:
            ws2.cell(row=2, column=1, value="Este usuario no tiene privilegios asignados.")
            ws2.merge_cells(start_row=2, end_row=2, start_column=1, end_column=len(headers))

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)

        filename = self._safe_filename(data["usuario"]["username"], "xlsx")
        response = HttpResponse(
            buf.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _collect_data(self, pk) -> dict:
        """Carga el árbol completo de accesos del usuario.

        Reusado por retrieve/pdf/xlsx. Resuelve el usuario, valida que exista,
        y construye el dict con datos básicos + counts + responsabilidades.
        """
        try:
            usuario_id = int(pk)
        except (TypeError, ValueError) as exc:
            raise Http404("ID de usuario inválido.") from exc

        Usuario = get_user_model()
        try:
            usuario = Usuario.objects.get(pk=usuario_id)
        except Usuario.DoesNotExist as exc:
            raise Http404("Usuario no encontrado.") from exc

        privs_activos_ids = set(
            ResponsabilidadUsuarioPrivilegio.objects.filter(
                responsabilidad_usuario__usuario=usuario
            ).values_list("privilegio_programa_id", flat=True)
        )

        ru_qs = (
            ResponsabilidadUsuario.objects.filter(usuario=usuario)
            .select_related("responsabilidad")
            .prefetch_related(
                "responsabilidad__menus__programas__programa__privilegios__privilegio",
                "responsabilidad__menus__programas__programa__subprogramas__programa_hijo__privilegios__privilegio",
            )
            .order_by("responsabilidad__orden")
        )

        responsabilidades = []
        total_programas = 0
        total_privilegios = 0

        for ru in ru_qs:
            resp = ru.responsabilidad
            menus_out, counts_resp = self._build_menus(resp, privs_activos_ids)
            total_programas += counts_resp["programas"]
            total_privilegios += counts_resp["privilegios"]
            responsabilidades.append(
                {
                    "id": resp.id,
                    "nombre": resp.nombre,
                    "icono": resp.icono,
                    "orden": resp.orden,
                    "counts": counts_resp,
                    "menus": menus_out,
                }
            )

        return {
            "usuario": {
                "id": usuario.id,
                "username": usuario.username,
                "nombre": (usuario.get_full_name() or "").strip() or usuario.username,
                "email": usuario.email,
                "estado": getattr(usuario, "estado", ""),
                "estado_display": (
                    usuario.get_estado_display() if hasattr(usuario, "get_estado_display") else ""
                ),
            },
            "counts": {
                "responsabilidades": len(responsabilidades),
                "programas": total_programas,
                "privilegios": total_privilegios,
            },
            "responsabilidades": responsabilidades,
        }

    @classmethod
    def _ordered_cols(cls, claves: set[str]) -> list[str]:
        """Ordena las claves de privilegio según PRIV_ORDER; las desconocidas al final alfabéticas."""

        def key(c: str) -> tuple[int, str]:
            try:
                return (cls.PRIV_ORDER.index(c), c)
            except ValueError:
                return (len(cls.PRIV_ORDER), c)

        return sorted(claves, key=key)

    @classmethod
    def _build_pdf_context(cls, data: dict) -> dict:
        """Pre-procesa el árbol para que el template Django pinte la matriz sin lógica de sets.

        Por cada menú calcula `cols` (lista ordenada de claves de privilegio
        únicas) y por cada programa una lista `cells` paralela a `cols` con
        flags `{disponible, activo}` para cada celda.
        """

        def build_cells(prog_privs: list[dict], cols: list[str]) -> list[dict]:
            por_clave = {p["clave"]: p for p in prog_privs}
            cells = []
            for c in cols:
                p = por_clave.get(c)
                cells.append(
                    {
                        "clave": c,
                        "disponible": p is not None,
                        "activo": bool(p and p["activo"]),
                    }
                )
            return cells

        responsabilidades = []
        for resp in data["responsabilidades"]:
            menus_out = []
            for menu in resp["menus"]:
                claves: set[str] = set()
                for prog in menu["programas"]:
                    claves.update(p["clave"] for p in prog["privilegios"])
                    for sub in prog["subprogramas"]:
                        claves.update(p["clave"] for p in sub["privilegios"])
                cols = cls._ordered_cols(claves)

                progs_out = []
                for prog in menu["programas"]:
                    progs_out.append(
                        {
                            "clave": prog["clave"],
                            "nombre": prog["nombre"],
                            "etiqueta": prog["etiqueta"],
                            "es_sub": False,
                            "cells": build_cells(prog["privilegios"], cols),
                        }
                    )
                    for sub in prog["subprogramas"]:
                        progs_out.append(
                            {
                                "clave": sub["clave"],
                                "nombre": sub["nombre"],
                                "etiqueta": sub.get("nombre", ""),
                                "es_sub": True,
                                "cells": build_cells(sub["privilegios"], cols),
                            }
                        )

                menus_out.append(
                    {
                        "etiqueta": menu["etiqueta"] or menu["nombre"],
                        "cols": cols,
                        "programas": progs_out,
                    }
                )
            responsabilidades.append(
                {
                    "nombre": resp["nombre"],
                    "counts": resp["counts"],
                    "menus": menus_out,
                }
            )

        return {
            "usuario": data["usuario"],
            "counts": data["counts"],
            "responsabilidades": responsabilidades,
            "fecha": timezone.localtime().strftime("%d/%m/%Y %H:%M"),
        }

    @staticmethod
    def _write_xlsx_program_rows(ws, row_idx: int, resp: dict, menu: dict, prog: dict) -> int:
        """Escribe en la hoja XLSX una fila por cada privilegio ACTIVO del programa.

        Devuelve el próximo row_idx libre.
        """
        tipo_label = "Subprograma" if prog.get("tipo") == 1 else "Programa"
        if prog.get("tipo") == 2:
            tipo_label = "Función"
        for priv in prog["privilegios"]:
            if not priv["activo"]:
                continue
            ws.cell(row=row_idx, column=1, value=resp["nombre"])
            ws.cell(row=row_idx, column=2, value=resp["orden"])
            ws.cell(row=row_idx, column=3, value=menu["etiqueta"] or menu["nombre"])
            ws.cell(row=row_idx, column=4, value=prog["clave"])
            ws.cell(row=row_idx, column=5, value=prog["nombre"])
            ws.cell(row=row_idx, column=6, value=tipo_label)
            ws.cell(row=row_idx, column=7, value=priv["clave"])
            ws.cell(row=row_idx, column=8, value=priv["nombre"])
            row_idx += 1
        return row_idx

    @staticmethod
    def _safe_filename(username: str, ext: str) -> str:
        """Construye un filename ASCII-safe para Content-Disposition."""
        safe = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in username)
        ts = datetime.now().strftime("%Y%m%d_%H%M")
        return f"accesos_{safe}_{ts}.{ext}"

    @staticmethod
    def _build_menus(responsabilidad: Responsabilidad, privs_activos_ids: set[int]):
        """Construye los menús de una Responsabilidad con sus programas y subprogramas.

        Retorna (lista_menus, counts) donde counts agrega programas y privilegios
        activos de toda la Responsabilidad para mostrar en el header del bloque.
        """

        def _privs(programa: Programa) -> tuple[list[dict], int]:
            """Lista de privilegios del programa con flag activo + count activos."""
            out = []
            activos = 0
            for pp in programa.privilegios.all():
                if not pp.activo or not pp.privilegio.activo:
                    continue
                es_activo = pp.id in privs_activos_ids
                if es_activo:
                    activos += 1
                out.append(
                    {
                        "clave": pp.privilegio.clave,
                        "nombre": pp.privilegio.nombre,
                        "activo": es_activo,
                    }
                )
            return out, activos

        def _subprogramas(programa: Programa) -> tuple[list[dict], int, int]:
            """Subprogramas del programa con sus propios privilegios. Devuelve
            (lista, total_programas_contados, total_privilegios_activos)."""
            sub_out = []
            sub_count = 0
            sub_priv_activos = 0
            for sp in programa.subprogramas.all():
                if not sp.activo or not sp.programa_hijo.activo:
                    continue
                hijo = sp.programa_hijo
                privs, activos = _privs(hijo)
                sub_priv_activos += activos
                sub_count += 1
                sub_out.append(
                    {
                        "id": hijo.id,
                        "clave": hijo.clave,
                        "nombre": hijo.nombre,
                        "tipo": hijo.tipo,
                        "privilegios": privs,
                    }
                )
            return sub_out, sub_count, sub_priv_activos

        menus_qs = sorted(
            (m for m in responsabilidad.menus.all() if m.activo),
            key=lambda m: m.orden,
        )

        menus_out = []
        total_programas = 0
        total_privilegios = 0

        for menu in menus_qs:
            programas_out = []
            mp_ordenados = sorted(
                (mp for mp in menu.programas.all() if mp.activo and mp.programa.activo),
                key=lambda mp: mp.orden,
            )
            for mp in mp_ordenados:
                prog = mp.programa
                privs, priv_activos = _privs(prog)
                subs, sub_count, sub_priv_activos = _subprogramas(prog)
                total_programas += 1 + sub_count
                total_privilegios += priv_activos + sub_priv_activos
                programas_out.append(
                    {
                        "id": prog.id,
                        "menu_programa_id": mp.id,
                        "clave": prog.clave,
                        "nombre": prog.nombre,
                        "etiqueta": mp.etiqueta,
                        "tipo": prog.tipo,
                        "orden": mp.orden,
                        "privilegios": privs,
                        "subprogramas": subs,
                    }
                )
            menus_out.append(
                {
                    "id": menu.id,
                    "nombre": menu.nombre,
                    "etiqueta": menu.etiqueta,
                    "icono": menu.icono,
                    "orden": menu.orden,
                    "programas": programas_out,
                }
            )

        counts = {
            "menus": len(menus_out),
            "programas": total_programas,
            "privilegios": total_privilegios,
        }
        return menus_out, counts


# ---------------------------------------------------------------------------
# Bitácoras (read-only)
# ---------------------------------------------------------------------------


class BitacoraAccesoViewSet(viewsets.ReadOnlyModelViewSet):
    """Viewer read-only de eventos de autenticación — épica 1.38.

    Solo list + retrieve. La población es automática (épica 1.22 — middleware
    + signals de Django Auth). El export a Excel lo hace el cliente con el
    `exportData()` nativo de Smart.UI Grid sobre el dataset filtrado en
    pantalla (incluye los filtros por columna).

    Filtros disponibles:
      - ?tipo=LOGIN_OK|LOGIN_FALLIDO|LOGOUT|SESION_EXPIRADA|...
      - ?usuario=<id>
      - ?ip=<texto>
      - ?fecha_hora__gte=<iso>&fecha_hora__lte=<iso>
      - ?search=<texto>  (username_intentado, ip, motivo)
      - ?ordering=fecha_hora|-fecha_hora|tipo|-tipo
    """

    queryset = BitacoraAcceso.objects.select_related("usuario").all()
    serializer_class = BitacoraAccesoSerializer
    permission_classes = [PrivilegioPorAccion]
    programa_clave = "SEG_BITACORA_ACCESO_LIST"
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = {
        "tipo": ["exact"],
        "usuario": ["exact"],
        "ip": ["exact", "icontains"],
        "fecha_hora": ["gte", "lte"],
    }
    search_fields = ["username_intentado", "ip", "motivo"]
    ordering_fields = ["fecha_hora", "tipo"]
    ordering = ["-fecha_hora"]


class BitacoraAccionViewSet(viewsets.ReadOnlyModelViewSet):
    """Viewer read-only de acciones operativas — épica 1.39.

    Solo list + retrieve. En retrieve se incluyen `datos_antes` y
    `datos_despues` (omitidos del list para mantener payloads chicos).

    Filtros disponibles:
      - ?accion=CREATE|UPDATE|DELETE|EXPORT|PRINT|AUTORIZAR|...
      - ?usuario=<id>
      - ?programa=<id>
      - ?tabla_afectada=<texto>
      - ?registro_id=<int>
      - ?fecha_hora__gte=<iso>&fecha_hora__lte=<iso>
      - ?search=<texto>  (descripcion, tabla_afectada, ip)
      - ?ordering=fecha_hora|-fecha_hora|accion|-accion
    """

    queryset = BitacoraAccion.objects.select_related(
        "usuario", "programa", "subprograma", "privilegio"
    ).all()
    permission_classes = [PrivilegioPorAccion]
    programa_clave = "SEG_BITACORA_ACCION_LIST"
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = {
        "accion": ["exact"],
        "usuario": ["exact"],
        "programa": ["exact"],
        "tabla_afectada": ["exact", "icontains"],
        "registro_id": ["exact"],
        "fecha_hora": ["gte", "lte"],
    }
    search_fields = ["descripcion", "tabla_afectada", "ip"]
    ordering_fields = ["fecha_hora", "accion"]
    ordering = ["-fecha_hora"]

    def get_serializer_class(self):
        if self.action == "retrieve":
            return BitacoraAccionDetailSerializer
        return BitacoraAccionSerializer


# ---------------------------------------------------------------------------
# Dashboard del módulo Seguridad — épica 1.24
# ---------------------------------------------------------------------------

DIAS_ES_CORTO = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]


class DashboardSeguridadViewSet(viewsets.ViewSet):
    """Endpoint agregado read-only que alimenta el dashboard del módulo Seguridad.

    Un solo GET devuelve KPIs, charts y listas para evitar N requests desde JS.
    Todos los cálculos se hacen sobre modelos ya existentes (Usuario, SegundoFactor,
    BitacoraAcceso, BitacoraAccion, django_session). Sin estado intermedio en BD.
    """

    permission_classes = [PrivilegioPorAccion]
    programa_clave = "SEG_DASHBOARD_LIST"
    privilegio_por_accion_extra = {
        "resumen": "CONS",
    }

    @action(detail=False, methods=["get"], url_path="resumen")
    def resumen(self, request):
        Usuario = get_user_model()
        now = timezone.now()
        now_local = timezone.localtime(now)
        hace_24h = now - timedelta(hours=24)
        hace_48h = now - timedelta(hours=48)
        hace_7d = now - timedelta(days=7)

        return Response(
            {
                "kpis": self._kpis(Usuario, now, hace_24h, hace_48h, hace_7d),
                "logins_7d": self._logins_7d(now_local),
                "distribucion_tipo_usuario": self._distribucion_tipo_usuario(Usuario),
                "pendientes_activacion": self._pendientes_activacion(Usuario, now),
                "intentos_sospechosos_24h": self._intentos_sospechosos(hace_24h, now_local),
                "bitacora_reciente": self._bitacora_reciente(now_local),
            }
        )

    # ------------------------------------------------------------------
    # KPIs
    # ------------------------------------------------------------------

    def _kpis(self, Usuario, now, hace_24h, hace_48h, hace_7d):
        # Usuarios activos + delta (nuevos en últimos 7 días con estado active).
        usuarios_activos = Usuario.objects.filter(estado="active").count()
        nuevos_7d = Usuario.objects.filter(estado="active", fecha_alta__gte=hace_7d).count()

        # Sesiones activas = sesiones del backend de Django que aún no expiran.
        # Decoder distinct para contar usuarios únicos (no sesiones duplicadas
        # del mismo usuario en distintos navegadores).
        sesiones_activas, usuarios_unicos = self._contar_sesiones_activas(now)

        # Intentos fallidos en últimas 24h vs 24h previas.
        intentos_24h = BitacoraAcceso.objects.filter(
            tipo=BitacoraAcceso.Tipo.LOGIN_FALLIDO, fecha_hora__gte=hace_24h
        ).count()
        intentos_prev = BitacoraAcceso.objects.filter(
            tipo=BitacoraAcceso.Tipo.LOGIN_FALLIDO,
            fecha_hora__gte=hace_48h,
            fecha_hora__lt=hace_24h,
        ).count()
        delta_intentos = intentos_24h - intentos_prev

        # Cobertura 2FA: porcentaje de usuarios activos con SegundoFactor activo.
        # Alerta separada: ADMIN/DIRECTOR sin 2FA (perfiles de alto privilegio).
        cobertura, alta_priv_sin_2fa = self._cobertura_2fa(Usuario)

        # Passwords dentro de su ventana de aviso de caducidad (por TipoUsuario).
        password_caducidad = self._password_proximos_caducar(Usuario, now)

        return {
            "usuarios_activos": {
                "valor": usuarios_activos,
                "delta_label": (
                    f"+{nuevos_7d} nuevos esta semana"
                    if nuevos_7d > 0
                    else "Sin nuevos esta semana"
                ),
                "delta_dir": "up" if nuevos_7d > 0 else "flat",
            },
            "sesiones_activas": {
                "valor": sesiones_activas,
                "delta_label": (
                    f"{usuarios_unicos} {'usuario único' if usuarios_unicos == 1 else 'usuarios únicos'}"
                ),
                "delta_dir": "flat",
            },
            "intentos_fallidos_24h": {
                "valor": intentos_24h,
                "delta_label": self._delta_intentos_label(delta_intentos),
                "delta_dir": (
                    "alert" if delta_intentos > 0 else "down" if delta_intentos < 0 else "flat"
                ),
            },
            "cobertura_2fa": {
                "valor": f"{cobertura}%",
                "delta_label": (
                    f"{alta_priv_sin_2fa} ADMIN/DIRECTOR sin 2FA"
                    if alta_priv_sin_2fa > 0
                    else "Cobertura completa en perfiles críticos"
                ),
                "delta_dir": "alert" if alta_priv_sin_2fa > 0 else "up",
            },
            "password_proximos_caducar": {
                "valor": password_caducidad,
                "delta_label": (
                    "dentro de su ventana de aviso"
                    if password_caducidad > 0
                    else "ninguno por caducar pronto"
                ),
                "delta_dir": "alert" if password_caducidad > 0 else "flat",
            },
        }

    @staticmethod
    def _delta_intentos_label(delta):
        if delta > 0:
            return f"+{delta} vs 24 h previas"
        if delta < 0:
            return f"{delta} vs 24 h previas"
        return "Sin cambio vs 24 h previas"

    @staticmethod
    def _contar_sesiones_activas(now):
        """Cuenta sesiones vivas en el cache backend (Redis en este proyecto).

        Funciona con `SESSION_ENGINE = django.contrib.sessions.backends.cache`.
        Si el cache backend no expone un cliente con `scan_iter`, regresa (0, 0)
        para no romper el dashboard (un dashboard que tira excepciones es peor
        que uno que muestra cero para una sola tarjeta).

        Las keys de sesión cache de Django tienen el formato
        ":<version>:django.contrib.sessions.cache<session_key>", por eso el
        scan usa el patrón "*sessions.cache*" — robusto al version prefix.
        """
        try:
            client = cache._cache.get_client(write=False)
        except AttributeError:
            # Backend de cache distinto al RedisCache nativo de Django 5.
            # No es bloqueante; el dashboard sigue funcionando.
            logger.warning("Cache backend sin get_client(); no se pueden contar sesiones activas.")
            return 0, 0

        total = 0
        usuarios_unicos: set[str] = set()
        marker = "django.contrib.sessions.cache"
        try:
            for raw_key in client.scan_iter(match=f"*{marker}*", count=200):
                key = raw_key.decode() if isinstance(raw_key, bytes) else raw_key
                idx = key.find(marker)
                if idx < 0:
                    continue
                session_key = key[idx + len(marker) :]
                if not session_key:
                    continue
                total += 1
                # Carga lazy del store: no tira excepción si la sesión ya venció.
                store = SessionStore(session_key=session_key)
                uid = store.get("_auth_user_id")
                if uid:
                    usuarios_unicos.add(str(uid))
        except Exception:  # pylint: disable=broad-except
            # Cualquier error de conexión a Redis no debe romper el dashboard.
            logger.exception("Error contando sesiones activas en Redis.")
            return 0, 0

        return total, len(usuarios_unicos)

    @staticmethod
    def _cobertura_2fa(Usuario):
        total_activos = Usuario.objects.filter(estado="active").count()
        con_2fa = Usuario.objects.filter(
            estado="active",
            segundo_factor__activo=True,
        ).count()
        pct = round(con_2fa / total_activos * 100) if total_activos else 0
        alta_priv_sin_2fa = (
            Usuario.objects.filter(
                estado="active",
                tipo_usuario__clave__in=["ADMIN", "DIRECTOR"],
            )
            .exclude(segundo_factor__activo=True)
            .count()
        )
        return pct, alta_priv_sin_2fa

    @staticmethod
    def _password_proximos_caducar(Usuario, now):
        """Cuenta usuarios activos dentro de la ventana de aviso de su TipoUsuario.

        Regla por usuario: si TipoUsuario tiene dias_caducidad_password y
        dias_aviso_caducidad, está dentro de la ventana cuando
        fecha_ultimo_cambio_password está entre (vence - aviso) y vence.
        """
        count = 0
        qs = Usuario.objects.filter(
            estado="active",
            tipo_usuario__dias_caducidad_password__isnull=False,
            tipo_usuario__dias_aviso_caducidad__isnull=False,
            fecha_ultimo_cambio_password__isnull=False,
        ).select_related("tipo_usuario")
        for u in qs.only(
            "fecha_ultimo_cambio_password",
            "tipo_usuario__dias_caducidad_password",
            "tipo_usuario__dias_aviso_caducidad",
        ):
            vence = u.fecha_ultimo_cambio_password + timedelta(
                days=u.tipo_usuario.dias_caducidad_password
            )
            inicio_aviso = vence - timedelta(days=u.tipo_usuario.dias_aviso_caducidad)
            if inicio_aviso <= now <= vence:
                count += 1
        return count

    # ------------------------------------------------------------------
    # Charts
    # ------------------------------------------------------------------

    @staticmethod
    def _logins_7d(now_local):
        """Devuelve buckets diarios de logins (exitosos / fallidos) de últimos 7 días.

        El bucket más a la derecha es 'hoy'. Si un día no tiene registros aparece
        igual con ceros para que el chart no se rompa.
        """
        hoy = now_local.date()
        # 7 días terminando en hoy
        dias = [hoy - timedelta(days=i) for i in range(6, -1, -1)]
        # Agregación: rango global y luego contar por día
        inicio = timezone.make_aware(
            datetime.combine(dias[0], datetime.min.time()),
            timezone.get_current_timezone(),
        )
        eventos = BitacoraAcceso.objects.filter(
            fecha_hora__gte=inicio,
            tipo__in=[BitacoraAcceso.Tipo.LOGIN_OK, BitacoraAcceso.Tipo.LOGIN_FALLIDO],
        ).values_list("fecha_hora", "tipo")

        buckets = {d: {"exitosos": 0, "fallidos": 0} for d in dias}
        tz = timezone.get_current_timezone()
        for fecha_hora, tipo in eventos:
            local = fecha_hora.astimezone(tz).date()
            if local not in buckets:
                continue
            if tipo == BitacoraAcceso.Tipo.LOGIN_OK:
                buckets[local]["exitosos"] += 1
            else:
                buckets[local]["fallidos"] += 1

        return [
            {
                "dia": DIAS_ES_CORTO[d.weekday()],
                "fecha_iso": d.isoformat(),
                "exitosos": buckets[d]["exitosos"],
                "fallidos": buckets[d]["fallidos"],
            }
            for d in dias
        ]

    @staticmethod
    def _distribucion_tipo_usuario(Usuario):
        """Conteo de usuarios activos por TipoUsuario, ordenado por count desc.

        Solo incluye usuarios con tipo_usuario asignado (los huérfanos se omiten;
        en la práctica no debería haber con el modelo actual, pero defensivo).
        """
        rows = (
            Usuario.objects.filter(estado="active", tipo_usuario__isnull=False)
            .values(
                "tipo_usuario__clave",
                "tipo_usuario__nombre",
                "tipo_usuario__color",
            )
            .annotate(count=Count("id"))
            .order_by("-count", "tipo_usuario__clave")
        )
        return [
            {
                "clave": r["tipo_usuario__clave"],
                "nombre": r["tipo_usuario__nombre"],
                "color": r["tipo_usuario__color"],
                "count": r["count"],
            }
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Listas
    # ------------------------------------------------------------------

    @staticmethod
    def _pendientes_activacion(Usuario, now):
        """Top 5 usuarios pendientes de activación, más recientes primero.

        Marca `expira_pronto=True` cuando el link de activación vence en
        menos de 24 h o ya venció.
        """
        qs = (
            Usuario.objects.filter(estado="pending")
            .only(
                "username",
                "first_name",
                "last_name",
                "email",
                "fecha_link_activacion",
                "link_activacion_expira",
            )
            .order_by("-fecha_link_activacion", "-fecha_alta")[:5]
        )
        out = []
        for u in qs:
            referencia = u.fecha_link_activacion or u.fecha_alta
            hace = _humanizar_hace(now, referencia) if referencia else "sin link enviado"
            expira = u.link_activacion_expira
            expira_pronto = bool(expira and (expira - now) <= timedelta(hours=24))
            out.append(
                {
                    "username": u.username,
                    "nombre_completo": u.get_full_name() or u.username,
                    "email": u.email,
                    "hace": hace,
                    "expira_pronto": expira_pronto,
                }
            )
        return out

    @staticmethod
    def _intentos_sospechosos(hace_24h, now_local):
        """Top 5 grupos sospechosos de últimas 24h: (ip, username_intentado) con count>=2.

        Cada grupo aparece como una fila con el motivo del último intento,
        el count total y la hora del último.
        """
        eventos = list(
            BitacoraAcceso.objects.filter(
                tipo=BitacoraAcceso.Tipo.LOGIN_FALLIDO, fecha_hora__gte=hace_24h
            )
            .only("ip", "username_intentado", "motivo", "fecha_hora")
            .order_by("-fecha_hora")[:500]
        )
        grupos: dict[tuple[str, str], dict] = defaultdict(
            lambda: {"count": 0, "ultimo_motivo": "", "ultima_fecha": None}
        )
        tz = timezone.get_current_timezone()
        for ev in eventos:
            key = (ev.ip or "", ev.username_intentado or "")
            g = grupos[key]
            g["count"] += 1
            if g["ultima_fecha"] is None or ev.fecha_hora > g["ultima_fecha"]:
                g["ultima_fecha"] = ev.fecha_hora
                g["ultimo_motivo"] = ev.motivo or "Contraseña incorrecta"

        filtrados = [(k, v) for k, v in grupos.items() if v["count"] >= 2]
        filtrados.sort(key=lambda kv: (-kv[1]["count"], -kv[1]["ultima_fecha"].timestamp()))
        out = []
        for (ip, username_intentado), v in filtrados[:5]:
            hora_local = v["ultima_fecha"].astimezone(tz).strftime("%H:%M")
            out.append(
                {
                    "hora_local": hora_local,
                    "username": username_intentado or None,
                    "ip": ip or "—",
                    "intentos": v["count"],
                    "motivo": v["ultimo_motivo"],
                }
            )
        return out

    @staticmethod
    def _bitacora_reciente(now_local):
        """Últimas 6 acciones de bitácora de acción, con severity inferida."""
        tz = timezone.get_current_timezone()
        acciones_warn = {
            BitacoraAccion.Accion.DELETE,
            BitacoraAccion.Accion.INACTIVAR,
            BitacoraAccion.Accion.RESETEAR_2FA,
            BitacoraAccion.Accion.RESTABLECER_PWD,
            BitacoraAccion.Accion.CANCELAR_INVITACION,
        }
        rows = (
            BitacoraAccion.objects.select_related("usuario", "programa")
            .only(
                "fecha_hora",
                "accion",
                "tabla_afectada",
                "descripcion",
                "usuario__username",
                "usuario__first_name",
                "usuario__last_name",
                "programa__nombre",
            )
            .order_by("-fecha_hora")[:6]
        )
        out = []
        for r in rows:
            actor = (r.usuario.get_full_name() or r.usuario.username) if r.usuario else "Sistema"
            accion_legible = r.get_accion_display().lower()
            target = r.descripcion or r.tabla_afectada or (r.programa.nombre if r.programa else "")
            severity = "warn" if r.accion in acciones_warn else "info"
            out.append(
                {
                    "hora_local": r.fecha_hora.astimezone(tz).strftime("%H:%M"),
                    "actor": actor,
                    "accion_legible": accion_legible,
                    "target": target,
                    "severity": severity,
                }
            )
        return out


def _humanizar_hace(now, referencia):
    """Convierte un timestamp pasado en una expresión 'hace N {unidad}' es-MX.

    Granularidad: minutos < 1 h, horas < 24 h, días < 30, después meses.
    """
    delta = now - referencia
    if delta.total_seconds() < 60:
        return "hace unos segundos"
    minutos = int(delta.total_seconds() // 60)
    if minutos < 60:
        return f"hace {minutos} {'minuto' if minutos == 1 else 'minutos'}"
    horas = minutos // 60
    if horas < 24:
        return f"hace {horas} {'hora' if horas == 1 else 'horas'}"
    dias = delta.days
    if dias < 30:
        return f"hace {dias} {'día' if dias == 1 else 'días'}"
    meses = dias // 30
    return f"hace {meses} {'mes' if meses == 1 else 'meses'}"
