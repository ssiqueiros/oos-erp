from django.urls import URLPattern, URLResolver, path

from apps.accounts import views

app_name = "accounts"

urlpatterns: list[URLPattern | URLResolver] = [
    # Tipos de usuario (CRUD estándar — épica 1.25)
    path("tipos-usuario/", views.tipos_usuario_list, name="tipos_usuario_list"),
    # Usuarios (CRUD con slideover de 2 tabs — épica 1.8)
    path("usuarios/", views.usuarios_list, name="usuarios_list"),
    # Logout propio (épica 1.8-B) — funciona para cualquier usuario, no solo staff
    path("logout/", views.logout, name="logout"),
    # Login propio + recuperación + caducidad (épica 1.6) — vistas públicas
    path("login/", views.login_view, name="login"),
    path("recuperar-password/", views.recuperar_password_view, name="recuperar_password"),
    path("password-caducado/", views.password_caducado_view, name="password_caducado"),
    path("verificar-mfa/", views.verificar_mfa_view, name="verificar_mfa"),
    path("enrolar-mfa/", views.enrolar_mfa_view, name="enrolar_mfa"),
    # Activación y restablecimiento de password (épica 1.8-B) — vistas públicas
    path("usuarios/activar/<str:uidb64>/<str:token>/", views.activar, name="activar"),
    path(
        "usuarios/restablecer/<str:uidb64>/<str:token>/",
        views.restablecer,
        name="restablecer",
    ),
    path(
        "usuarios/password-restablecida/",
        views.password_restablecida,
        name="password_restablecida",
    ),
]
