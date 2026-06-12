"""Factories factory_boy para los modelos de generales."""

import factory
from factory.django import DjangoModelFactory

from apps.generales.models import Empresa, Sucursal


class EmpresaFactory(DjangoModelFactory):
    class Meta:
        model = Empresa
        django_get_or_create = ("clave",)

    clave = factory.Sequence(lambda n: f"EMP{n:03d}")
    razon_social = factory.LazyAttribute(lambda obj: f"Empresa {obj.clave} SA de CV")
    activo = True


class SucursalFactory(DjangoModelFactory):
    class Meta:
        model = Sucursal
        django_get_or_create = ("empresa", "clave")

    empresa = factory.SubFactory(EmpresaFactory)
    clave = factory.Sequence(lambda n: f"SUC{n:03d}")
    nombre = factory.LazyAttribute(lambda obj: f"Sucursal {obj.clave}")
    activo = True
