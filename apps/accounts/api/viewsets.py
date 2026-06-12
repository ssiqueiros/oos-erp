from datetime import timedelta

from django.utils import timezone

from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.api.serializers import TipoUsuarioSerializer, UsuarioSerializer
from apps.accounts.models import TipoUsuario, Usuario
from apps.accounts.services.email import MOTIVO_ACTIVACION, MOTIVO_RESTABLECIMIENTO, enviar_link
from apps.seguridad.auditoria import log_accion
from apps.seguridad.models import SegundoFactor
from apps.seguridad.permissions import PrivilegioPorAccion

LINK_ACTIVACION_TTL_HORAS = 1


class TipoUsuarioViewSet(viewsets.ModelViewSet):
    """CRUD JSON para Tipos de usuario.

    Filtros disponibles:
      - ?activo=true|false
      - ?color=success|warning|danger|info|neutral
      - ?requiere_mfa=true|false
      - ?search=<texto> (busca en clave y nombre)
      - ?ordering=clave|-clave|nombre|-nombre|fecha_modificacion
    """

    queryset = TipoUsuario.objects.all()
    serializer_class = TipoUsuarioSerializer
    permission_classes = [PrivilegioPorAccion]
    programa_clave = "SEG_TIPOS_USUARIO_LIST"
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["activo", "color", "requiere_mfa"]
    search_fields = ["clave", "nombre"]
    ordering_fields = ["clave", "nombre", "color", "requiere_mfa", "fecha_modificacion"]
    ordering = ["clave"]


class UsuarioViewSet(viewsets.ModelViewSet):
    """CRUD JSON para Usuarios (épica 1.8).

    Filtros disponibles:
      - ?estado=active|pending|inactive
      - ?tipo_usuario=<id>
      - ?search=<texto> (busca en username, email, clave_empleado, first_name, last_name)
      - ?ordering=username|-username|email|last_login|fecha_modificacion

    Acciones custom (POST a /api/accounts/usuarios/{id}/<accion>/):
      - reenviar-link-activacion: genera nuevo link y envía correo (TTL 1h)
      - inactivar: estado → inactive (body requiere motivo)
      - cancelar-invitacion: estado → inactive + limpia fechas de link (cuenta pending)
      - reactivar: estado → pending + nuevo link + correo
      - resetear-2fa: elimina SegundoFactor (body requiere motivo)
      - restablecer-pwd: manda correo de restablecimiento a usuario activo
    """

    queryset = Usuario.objects.select_related("tipo_usuario", "segundo_factor").all()
    serializer_class = UsuarioSerializer
    permission_classes = [PrivilegioPorAccion]
    programa_clave = "SEG_USUARIOS_LIST"
    privilegio_por_accion_extra = {
        "reenviar_link_activacion": "MOD",
        "inactivar": "DEL",
        "cancelar_invitacion": "DEL",
        "reactivar": "MOD",
        "resetear_2fa": "MOD",
        "restablecer_pwd": "MOD",
    }
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["estado", "tipo_usuario", "is_active"]
    search_fields = ["username", "email", "clave_empleado", "first_name", "last_name"]
    ordering_fields = ["username", "email", "last_login", "fecha_modificacion", "estado"]
    ordering = ["username"]

    def get_queryset(self):
        """Filtro custom `?excluir_inactivos=true` oculta solo los `inactive`.

        Los `pending` (esperando activación) siguen visibles porque son cuentas
        que el admin acaba de crear y necesita poder gestionar — no son
        "inactivas" en el sentido OOS del término.
        """
        qs = super().get_queryset()
        if self.request.query_params.get("excluir_inactivos") == "true":
            qs = qs.exclude(estado="inactive")
        return qs

    def perform_create(self, serializer: UsuarioSerializer) -> None:
        """Al crear: estado=pending, se genera link de activación y se envía correo."""
        ahora = timezone.now()
        usuario = serializer.save(
            estado="pending",
            fecha_link_activacion=ahora,
            link_activacion_expira=ahora + timedelta(hours=LINK_ACTIVACION_TTL_HORAS),
        )
        # Password aleatorio inutilizable. El usuario establecerá uno propio
        # al activar la cuenta vía link.
        usuario.set_unusable_password()
        usuario.save(update_fields=["password"])
        enviar_link(usuario, MOTIVO_ACTIVACION)

    @action(detail=True, methods=["post"], url_path="reenviar-link-activacion")
    def reenviar_link_activacion(self, request, pk=None):
        usuario = self.get_object()
        ahora = timezone.now()
        usuario.fecha_link_activacion = ahora
        usuario.link_activacion_expira = ahora + timedelta(hours=LINK_ACTIVACION_TTL_HORAS)
        usuario.save(update_fields=["fecha_link_activacion", "link_activacion_expira"])
        envio_ok = enviar_link(usuario, MOTIVO_ACTIVACION)
        log_accion(
            request,
            "SEG_USUARIOS_LIST",
            "REENVIAR_LINK",
            tabla_afectada=Usuario._meta.db_table,
            registro_id=usuario.pk,
            descripcion=f"Reenvío de link de activación a {usuario.username}",
        )
        return Response(
            {
                "detail": "Link de activación regenerado y enviado por correo.",
                "fecha_link_activacion": usuario.fecha_link_activacion,
                "link_activacion_expira": usuario.link_activacion_expira,
                "correo_enviado": envio_ok,
            },
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="cancelar-invitacion")
    def cancelar_invitacion(self, request, pk=None):
        """Cancela una invitación pendiente. La cuenta pasa a `inactive` y
        se invalida el link (limpiando fechas). Requiere motivo en body.

        Solo aplica a cuentas en estado `pending`; para `active` usar `inactivar`.
        """
        motivo = (request.data.get("motivo") or "").strip()
        if not motivo:
            return Response(
                {"motivo": ["El motivo es obligatorio."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        usuario = self.get_object()
        if usuario.estado != "pending":
            return Response(
                {"detail": "Solo se pueden cancelar invitaciones de cuentas pendientes."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        usuario.estado = "inactive"
        usuario.fecha_link_activacion = None
        usuario.link_activacion_expira = None
        usuario.save(
            update_fields=[
                "estado",
                "is_active",
                "fecha_link_activacion",
                "link_activacion_expira",
                "fecha_modificacion",
            ]
        )
        log_accion(
            request,
            "SEG_USUARIOS_LIST",
            "CANCELAR_INVITACION",
            tabla_afectada=Usuario._meta.db_table,
            registro_id=usuario.pk,
            descripcion=f"Cancelar invitación a {usuario.username}. Motivo: {motivo}",
        )
        return Response(
            {"detail": "Invitación cancelada.", "estado": usuario.estado},
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"])
    def inactivar(self, request, pk=None):
        motivo = (request.data.get("motivo") or "").strip()
        if not motivo:
            return Response(
                {"motivo": ["El motivo es obligatorio."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        usuario = self.get_object()
        usuario.estado = "inactive"
        usuario.save(update_fields=["estado", "is_active", "fecha_modificacion"])
        log_accion(
            request,
            "SEG_USUARIOS_LIST",
            "INACTIVAR",
            tabla_afectada=Usuario._meta.db_table,
            registro_id=usuario.pk,
            descripcion=f"Inactivar cuenta {usuario.username}. Motivo: {motivo}",
        )
        return Response(
            {"detail": "Cuenta inactivada.", "estado": usuario.estado},
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"])
    def reactivar(self, request, pk=None):
        usuario = self.get_object()
        ahora = timezone.now()
        usuario.estado = "pending"
        usuario.fecha_link_activacion = ahora
        usuario.link_activacion_expira = ahora + timedelta(hours=LINK_ACTIVACION_TTL_HORAS)
        usuario.save(
            update_fields=[
                "estado",
                "is_active",
                "fecha_link_activacion",
                "link_activacion_expira",
                "fecha_modificacion",
            ]
        )
        envio_ok = enviar_link(usuario, MOTIVO_ACTIVACION)
        log_accion(
            request,
            "SEG_USUARIOS_LIST",
            "REACTIVAR",
            tabla_afectada=Usuario._meta.db_table,
            registro_id=usuario.pk,
            descripcion=f"Reactivar cuenta {usuario.username}",
        )
        return Response(
            {
                "detail": "Cuenta reactivada. Se generó un nuevo link de activación y se envió por correo.",
                "estado": usuario.estado,
                "fecha_link_activacion": usuario.fecha_link_activacion,
                "link_activacion_expira": usuario.link_activacion_expira,
                "correo_enviado": envio_ok,
            },
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="resetear-2fa")
    def resetear_2fa(self, request, pk=None):
        motivo = (request.data.get("motivo") or "").strip()
        if not motivo:
            return Response(
                {"motivo": ["El motivo es obligatorio."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        usuario = self.get_object()
        eliminados, _ = SegundoFactor.objects.filter(usuario=usuario).delete()
        log_accion(
            request,
            "SEG_USUARIOS_LIST",
            "RESETEAR_2FA",
            tabla_afectada=Usuario._meta.db_table,
            registro_id=usuario.pk,
            descripcion=f"Reset 2FA de {usuario.username}. Motivo: {motivo}",
        )
        return Response(
            {
                "detail": (
                    "2FA reseteado. En el próximo inicio de sesión el usuario deberá configurarlo de nuevo."
                ),
                "tiene_2fa": False,
                "elimino_factor_existente": bool(eliminados),
            },
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="restablecer-pwd")
    def restablecer_pwd(self, request, pk=None):
        """Manda al usuario un correo con link para restablecer su contraseña.

        Solo aplica a cuentas `active`. Para cuentas pending/inactive el flujo
        correcto es reenviar el link de activación o reactivar.
        """
        usuario = self.get_object()
        if usuario.estado != "active":
            return Response(
                {
                    "detail": (
                        "Solo se puede restablecer contraseña a cuentas activas. "
                        "Para cuentas pendientes usa 'Reenviar link de activación'."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        envio_ok = enviar_link(usuario, MOTIVO_RESTABLECIMIENTO)
        log_accion(
            request,
            "SEG_USUARIOS_LIST",
            "RESTABLECER_PWD",
            tabla_afectada=Usuario._meta.db_table,
            registro_id=usuario.pk,
            descripcion=f"Solicitud de restablecimiento de contraseña a {usuario.username}",
        )
        return Response(
            {
                "detail": "Se envió el correo de restablecimiento al usuario.",
                "correo_enviado": envio_ok,
            },
            status=status.HTTP_200_OK,
        )
