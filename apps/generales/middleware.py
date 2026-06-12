"""
Middleware que captura el usuario autenticado de cada request y lo expone
a través de un thread-local para que el signal pre_save lo lea y complete
`creado_por` / `modificado_por` en cualquier modelo que herede de AuditableModel.
"""

import threading

_user_storage = threading.local()


def get_current_user():
    """Devuelve el usuario del request actual, o None si no hay request activo
    o si el usuario no está autenticado.
    """
    user = getattr(_user_storage, "value", None)
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    return user


class AuditableMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        _user_storage.value = getattr(request, "user", None)
        try:
            response = self.get_response(request)
        finally:
            _user_storage.value = None
        return response
