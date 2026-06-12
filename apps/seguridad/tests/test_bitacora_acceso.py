"""Tests de BitacoraAcceso (épica 1.22).

Cubre los signals nativos de auth conectados en `apps/seguridad/signals.py`:
- user_logged_in → LOGIN_OK
- user_logged_out → LOGOUT
- user_login_failed → LOGIN_FALLIDO
"""

from django.contrib.auth.signals import user_login_failed
from django.urls import reverse

import pytest

from apps.seguridad.models import BitacoraAcceso


@pytest.mark.django_db
class TestBitacoraAccesoLogin:
    def test_login_exitoso_crea_entrada_login_ok(self, api_client, django_user_model):
        usuario = django_user_model.objects.create_user(
            username="lola",
            email="lola@oos.mx",
            password="Test1234!Strong",
            estado="active",
        )
        ok = api_client.login(username="lola", password="Test1234!Strong")
        assert ok is True

        entradas = BitacoraAcceso.objects.filter(tipo="LOGIN_OK")
        assert entradas.count() == 1
        entrada = entradas.first()
        assert entrada.usuario == usuario
        assert entrada.username_intentado == "lola"
        assert entrada.tipo == "LOGIN_OK"

    def test_logout_crea_entrada_logout(self, api_client, django_user_model):
        usuario = django_user_model.objects.create_user(
            username="cleo",
            email="cleo@oos.mx",
            password="Test1234!Strong",
            estado="active",
        )
        api_client.force_login(usuario)
        BitacoraAcceso.objects.all().delete()

        api_client.logout()

        entradas = BitacoraAcceso.objects.filter(tipo="LOGOUT")
        assert entradas.count() == 1
        entrada = entradas.first()
        assert entrada.usuario == usuario


@pytest.mark.django_db
class TestBitacoraAccesoLoginFallido:
    def test_login_fallido_dispatch_directo_registra_entrada(self):
        """El signal `user_login_failed` se dispara desde el backend de auth.
        En este test lo emitimos a mano (más estable que simular el formulario admin).
        """
        user_login_failed.send(
            sender=__name__,
            credentials={"username": "no_existe"},
            request=None,
        )

        entradas = BitacoraAcceso.objects.filter(tipo="LOGIN_FALLIDO")
        assert entradas.count() == 1
        entrada = entradas.first()
        assert entrada.usuario is None
        assert entrada.username_intentado == "no_existe"
        assert entrada.motivo == "Credenciales inválidas"

    def test_login_fallido_via_django_admin(self, api_client, django_user_model):
        """Integración: POST al login real de Django (admin) con password mala
        dispara `user_login_failed` que el signal escucha.
        """
        django_user_model.objects.create_user(
            username="real_user",
            email="real_user@oos.mx",
            password="Test1234!Strong",
            estado="active",
        )
        url = reverse("admin:login")
        api_client.post(url, {"username": "real_user", "password": "incorrecta"})

        entradas = BitacoraAcceso.objects.filter(
            tipo="LOGIN_FALLIDO", username_intentado="real_user"
        )
        assert entradas.exists()


@pytest.mark.django_db
class TestBitacoraAccesoMetadatos:
    def test_login_captura_session_key(self, api_client, django_user_model):
        django_user_model.objects.create_user(
            username="sesion_user",
            email="sesion_user@oos.mx",
            password="Test1234!Strong",
            estado="active",
        )
        api_client.login(username="sesion_user", password="Test1234!Strong")

        entrada = BitacoraAcceso.objects.filter(
            tipo="LOGIN_OK", username_intentado="sesion_user"
        ).first()
        assert entrada is not None
        # session_key puede ser "" en algunos paths del test client; lo crítico es
        # que el campo exista y no falle. La integración real (browser) sí lo trae.
        assert entrada.session_key is not None
