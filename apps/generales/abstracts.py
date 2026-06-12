from django.conf import settings
from django.db import models


class AuditableModel(models.Model):
    fecha_alta = models.DateTimeField(auto_now_add=True, verbose_name="fecha de alta")
    fecha_modificacion = models.DateTimeField(auto_now=True, verbose_name="fecha de modificación")
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="creado por",
    )
    modificado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="modificado por",
    )

    class Meta:
        abstract = True
