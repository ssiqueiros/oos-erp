"""Tests del modelo Usuario — sincronización is_active ← estado (épica 1.25, migration 0005)."""

import pytest

from apps.accounts.models import Usuario
from apps.accounts.tests.factories import UsuarioFactory


@pytest.mark.django_db
class TestUsuarioEstadoSync:
    def test_estado_active_makes_is_active_true(self):
        u = UsuarioFactory(estado="active")
        u.refresh_from_db()
        assert u.estado == "active"
        assert u.is_active is True

    def test_estado_pending_makes_is_active_false(self):
        u = UsuarioFactory(estado="pending")
        u.refresh_from_db()
        assert u.estado == "pending"
        assert u.is_active is False

    def test_estado_inactive_makes_is_active_false(self):
        u = UsuarioFactory(estado="inactive")
        u.refresh_from_db()
        assert u.estado == "inactive"
        assert u.is_active is False

    def test_changing_estado_resyncs_is_active(self):
        """Edita un usuario active → inactive y verifica que is_active baja a False."""
        u = UsuarioFactory(estado="active")
        assert u.is_active is True
        u.estado = "inactive"
        u.save()
        u.refresh_from_db()
        assert u.is_active is False

    def test_reactivating_resyncs_is_active(self):
        """Edita un usuario inactive → active y verifica que is_active sube a True."""
        u = UsuarioFactory(estado="inactive")
        assert u.is_active is False
        u.estado = "active"
        u.save()
        u.refresh_from_db()
        assert u.is_active is True

    def test_default_estado_is_pending(self):
        """Si no se especifica estado al crear, default='pending' → is_active=False."""
        u = Usuario.objects.create(username="x_nuevo", email="x_nuevo@oos.mx")
        assert u.estado == "pending"
        assert u.is_active is False
