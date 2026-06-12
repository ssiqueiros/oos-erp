"""Factories factory_boy para los modelos de seguridad."""

import factory
from factory.django import DjangoModelFactory

from apps.seguridad.models import Parametro, Privilegio, Programa, Responsabilidad, SegundoFactor


class ParametroFactory(DjangoModelFactory):
    class Meta:
        model = Parametro
        django_get_or_create = ("clave",)

    clave = factory.Sequence(lambda n: f"PARAM_{n:04d}")
    nombre = factory.LazyAttribute(lambda obj: f"Parámetro {obj.clave}")
    descripcion = ""
    valor = ""
    tipo_dato = "string"
    categoria = "general"
    activo = True


class PrivilegioFactory(DjangoModelFactory):
    class Meta:
        model = Privilegio
        django_get_or_create = ("clave",)

    # Prefijo único TEST{n:03d} para no chocar con los Privilegios base
    # (CONS/ALTA/MOD/DEL/EXP) creados por el fixture privilegios_base.
    clave = factory.Sequence(lambda n: f"TEST{n:03d}")
    nombre = factory.LazyAttribute(lambda obj: f"Privilegio {obj.clave}")
    base = False
    orden = factory.Sequence(lambda n: n + 100)
    activo = True


class ProgramaFactory(DjangoModelFactory):
    class Meta:
        model = Programa
        django_get_or_create = ("clave",)

    # Prefijo único TST_PROG para no chocar con los Programas del fixture
    # (SEG_USUARIOS_LIST, SEG_PARAMETROS_LIST, etc.).
    clave = factory.Sequence(lambda n: f"TST_PROG_{n:04d}")
    nombre = factory.LazyAttribute(lambda obj: f"Programa {obj.clave}")
    descripcion = ""
    nombre_modulo = "test"
    url_name = factory.LazyAttribute(lambda obj: obj.clave.lower())
    tipo = Programa.Tipo.PROGRAMA
    activo = True


class ResponsabilidadFactory(DjangoModelFactory):
    class Meta:
        model = Responsabilidad
        django_get_or_create = ("nombre",)

    # Sufijo único T## para no chocar con las Responsabilidades base
    # (Seguridad/Generales) del fixture inicial.
    nombre = factory.Sequence(lambda n: f"Responsabilidad T{n:03d}")
    descripcion = ""
    # Empezar en 30 (las del fixture usan 10 y 20) y dejar margen para tests.
    orden = factory.Sequence(lambda n: 30 + n)
    icono = ""
    activo = True


class SegundoFactorFactory(DjangoModelFactory):
    class Meta:
        model = SegundoFactor
        django_get_or_create = ("usuario",)

    # usuario debe pasarse explícito (no hay default razonable)
    tipo = SegundoFactor.Tipo.TOTP
    secret_cifrado = "fake-encrypted-secret"
    activo = True
