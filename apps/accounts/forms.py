"""
Forms HTML del módulo accounts.

- `EstablecerPasswordForm` (1.8-B): usado por las vistas públicas de activación
  (`/usuarios/activar/...`), restablecimiento (`/usuarios/restablecer/...`) y
  caducidad por política (`/password-caducado/`).
- `LoginForm` (1.6): pantalla pública de inicio de sesión.
- `RecuperarPasswordForm` (1.6): pantalla pública de recuperación. Acepta tanto
  username como correo para que el usuario no tenga que recordar cuál usa.
"""

from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError


class EstablecerPasswordForm(forms.Form):
    """Form para establecer/restablecer la contraseña del usuario.

    Valida que ambas contraseñas coincidan y aplica los validators globales
    declarados en `AUTH_PASSWORD_VALIDATORS` (longitud, complejidad, palabras
    comunes, similitud con datos del usuario).
    """

    password = forms.CharField(
        label="Nueva contraseña",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        strip=False,
    )
    password_confirmacion = forms.CharField(
        label="Confirma la contraseña",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        strip=False,
    )

    def __init__(self, usuario, *args, **kwargs):
        self.usuario = usuario
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        pwd = cleaned.get("password")
        pwd2 = cleaned.get("password_confirmacion")
        if pwd and pwd2 and pwd != pwd2:
            self.add_error("password_confirmacion", "Las contraseñas no coinciden.")
        if pwd:
            try:
                validate_password(pwd, user=self.usuario)
            except ValidationError as e:
                for msg in e.messages:
                    self.add_error("password", msg)
        return cleaned

    def save(self):
        self.usuario.set_password(self.cleaned_data["password"])
        return self.usuario


class LoginForm(forms.Form):
    """Form de inicio de sesión.

    La autenticación real (existencia, bloqueo, caducidad, password) la maneja
    la view porque requiere coordinar varios servicios. Aquí solo validamos
    presencia de campos.
    """

    username = forms.CharField(
        label="Usuario",
        max_length=150,
        strip=True,
        widget=forms.TextInput(
            attrs={
                "autocomplete": "username",
                "autofocus": "autofocus",
                "placeholder": "usuario.corporativo",
            }
        ),
        error_messages={"required": "Ingresa tu usuario corporativo."},
    )
    password = forms.CharField(
        label="Contraseña",
        strip=False,
        widget=forms.PasswordInput(
            attrs={"autocomplete": "current-password", "placeholder": "••••••••"}
        ),
        error_messages={"required": "Ingresa tu contraseña."},
    )
    recordarme = forms.BooleanField(
        label="Recordarme en este equipo", required=False, initial=False
    )


class RecuperarPasswordForm(forms.Form):
    """Form de recuperación de contraseña. Acepta username o correo."""

    usuario_o_correo = forms.CharField(
        label="Usuario o correo",
        max_length=254,
        strip=True,
        widget=forms.TextInput(
            attrs={
                "autocomplete": "username",
                "autofocus": "autofocus",
                "placeholder": "usuario.corporativo",
            }
        ),
        error_messages={"required": "Ingresa tu usuario o correo."},
    )
