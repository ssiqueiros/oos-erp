"""
Signal handler global para auto-llenar `creado_por` y `modificado_por`
en cualquier modelo que herede de AuditableModel.
"""

from django.db.models.signals import pre_save
from django.dispatch import receiver

from apps.generales.abstracts import AuditableModel
from apps.generales.middleware import get_current_user


@receiver(pre_save)
def auditable_pre_save(sender, instance, **kwargs):
    if not isinstance(instance, AuditableModel):
        return

    user = get_current_user()
    if user is None:
        return

    if instance.pk is None and instance.creado_por_id is None:
        instance.creado_por = user

    instance.modificado_por = user
