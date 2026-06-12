"""
Validadores de password — épicas 1.8-B y 1.6.

`ComplexityValidator` (1.8-B): exige minúscula + mayúscula + dígito + símbolo.
`HistoryReuseValidator` (1.6): rechaza reutilizar las últimas N contraseñas del
usuario comparando contra los hashes guardados en `HistorialPassword`. N viene
del Parametro `PASSWORD_HISTORY_SIZE` (default 5).

La longitud mínima la maneja `MinimumLengthValidator` configurado en
`AUTH_PASSWORD_VALIDATORS`.
"""

import re

from django.contrib.auth.hashers import check_password
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _


class ComplexityValidator:
    """Exige mayúscula + minúscula + dígito + símbolo en el password."""

    REGEX_MINUSCULA = re.compile(r"[a-z]")
    REGEX_MAYUSCULA = re.compile(r"[A-Z]")
    REGEX_DIGITO = re.compile(r"\d")
    REGEX_SIMBOLO = re.compile(r"[^A-Za-z0-9]")

    def validate(self, password, user=None):
        faltantes = []
        if not self.REGEX_MINUSCULA.search(password):
            faltantes.append("una letra minúscula")
        if not self.REGEX_MAYUSCULA.search(password):
            faltantes.append("una letra mayúscula")
        if not self.REGEX_DIGITO.search(password):
            faltantes.append("un número")
        if not self.REGEX_SIMBOLO.search(password):
            faltantes.append("un símbolo (ej. ! ? # $ % &)")
        if faltantes:
            raise ValidationError(
                _("La contraseña debe contener al menos %(faltantes)s.")
                % {"faltantes": ", ".join(faltantes)},
                code="password_no_cumple_complejidad",
            )

    def get_help_text(self):
        return _(
            "La contraseña debe contener al menos una mayúscula, una minúscula, "
            "un número y un símbolo."
        )


class HistoryReuseValidator:
    """Rechaza el password si coincide con la contraseña actual del usuario o
    con alguna de las últimas N contraseñas guardadas en `HistorialPassword`.

    N se lee de `Parametro.PASSWORD_HISTORY_SIZE` (default 5). La comparación
    contra `user.password` cubre el caso de usuarios cuya pwd actual nunca
    quedó registrada en `HistorialPassword` (cuentas anteriores a la épica
    1.6, o pwd unusable). El validador no aplica si `user` es None.
    """

    def validate(self, password, user=None):
        if user is None or getattr(user, "pk", None) is None:
            return

        # Pwd actual del Usuario — también cuenta como "última" no reusable.
        # Si el hash está vacío o es unusable (set_unusable_password), check_password
        # devuelve False y simplemente pasamos al historial.
        if user.password and check_password(password, user.password):
            raise ValidationError(
                _("No puedes reutilizar tu contraseña actual."),
                code="password_reusado",
            )

        from apps.seguridad.models import HistorialPassword
        from apps.seguridad.parametros import get_password_history_size

        cantidad = get_password_history_size()
        if cantidad <= 0:
            return

        hashes_recientes = list(
            HistorialPassword.objects.filter(usuario=user)
            .order_by("-fecha_cambio")
            .values_list("password_hash", flat=True)[:cantidad]
        )
        for h in hashes_recientes:
            if h and check_password(password, h):
                raise ValidationError(
                    _("No puedes reutilizar una de tus %(n)d últimas contraseñas.")
                    % {"n": cantidad},
                    code="password_reusado",
                )

    def get_help_text(self):
        from apps.seguridad.parametros import get_password_history_size

        return _("No reutilices una de tus %(n)d últimas contraseñas.") % {
            "n": get_password_history_size()
        }
