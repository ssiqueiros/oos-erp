from django.contrib.auth.models import AbstractUser
from django.db import models


class Usuario(AbstractUser):
    """Usuario del sistema OOS 2.0.

    Modelo mínimo creado desde el arranque del proyecto para que
    AUTH_USER_MODEL sea custom ANTES de la primera migración (cambiarlo
    después es muy costoso). Se ampliará al migrar el módulo Seguridad
    (equivalente a SEG_USUARIO del OOS legado): tipo de usuario, empresa,
    sucursales asignadas, política de password, 2FA, etc.

    El soft delete es `is_active` heredado de AbstractUser.
    """

    fecha_alta = models.DateTimeField(auto_now_add=True, verbose_name="fecha de alta")
    fecha_modificacion = models.DateTimeField(auto_now=True, verbose_name="fecha de modificación")

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"
        ordering = ["username"]

    def __str__(self) -> str:
        return self.username
