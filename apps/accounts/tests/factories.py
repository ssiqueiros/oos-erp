"""Factories factory_boy para los modelos de accounts."""

import factory
from factory.django import DjangoModelFactory

from apps.accounts.models import TipoUsuario, Usuario


class TipoUsuarioFactory(DjangoModelFactory):
    class Meta:
        model = TipoUsuario
        django_get_or_create = ("clave",)

    clave = factory.Sequence(lambda n: f"TIPO{n:03d}")
    nombre = factory.LazyAttribute(lambda obj: f"Tipo {obj.clave}")
    color = "neutral"
    dias_caducidad_password = None
    dias_aviso_caducidad = None
    requiere_mfa = False
    activo = True


class UsuarioFactory(DjangoModelFactory):
    class Meta:
        model = Usuario
        django_get_or_create = ("username",)

    username = factory.Sequence(lambda n: f"usuario{n:04d}")
    first_name = factory.Faker("first_name", locale="es_MX")
    last_name = factory.Faker("last_name", locale="es_MX")
    email = factory.LazyAttribute(lambda obj: f"{obj.username}@oos.mx")
    estado = "active"
    tipo_usuario = factory.SubFactory(TipoUsuarioFactory)
