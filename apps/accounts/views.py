from typing import cast

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth import login as auth_login
from django.contrib.auth import logout as auth_logout
from django.contrib.auth.signals import user_login_failed
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST

from apps.accounts.forms import EstablecerPasswordForm, LoginForm, RecuperarPasswordForm
from apps.accounts.models import TipoUsuario, Usuario
from apps.accounts.services.email import MOTIVO_RESTABLECIMIENTO, enviar_link, validar_token
from apps.accounts.services.login import (
    password_caducado,
    registrar_intento_fallido,
    reset_intentos,
    usuario_esta_bloqueado,
)
from apps.accounts.services.mfa import (
    activar_sf_y_generar_backup,
    consumir_codigo_backup,
    crear_o_actualizar_sf_pendiente,
    descifrar_secret,
    enviar_codigo_email,
    generar_otpauth_uri,
    generar_qr_svg,
    mfa_esta_bloqueado,
    obtener_segundo_factor,
    registrar_intento_mfa_fallido,
    reset_intentos_mfa,
    segundos_para_reenvio_email,
    usuario_requiere_mfa,
    verificar_codigo_email,
    verificar_totp,
)
from apps.seguridad.decorators import require_privilegio
from apps.seguridad.models import HistorialPassword, Programa, SegundoFactor
from apps.seguridad.parametros import (
    get_email_domains_allowed,
    get_lockout_duration_min,
    get_mfa_lockout_duration_min,
)
from apps.seguridad.utils import resolver_responsabilidad_activa

SESSION_KEY_PWD_CADUCADO_USUARIO = "pwd_caducado_usuario_id"  # noqa: S105 — session key
SESSION_KEY_PWD_CADUCADO_NEXT = "pwd_caducado_next"  # noqa: S105 — session key
SESSION_KEY_MFA_USUARIO = "mfa_pending_usuario_id"
SESSION_KEY_MFA_NEXT = "mfa_pending_next"
SESSION_KEY_MFA_RECORDARME = "mfa_pending_recordarme"

SESSION_KEY_ENROLAR_USUARIO = "enrolar_mfa_usuario_id"
SESSION_KEY_ENROLAR_NEXT = "enrolar_mfa_next"
SESSION_KEY_ENROLAR_RECORDARME = "enrolar_mfa_recordarme"
SESSION_KEY_ENROLAR_BACKUP = "enrolar_mfa_backup_codes"
SESSION_KEY_ENROLAR_METODO = "enrolar_mfa_metodo"


def _get_programa(clave: str) -> Programa | None:
    """Devuelve el Programa con la clave dada o None si no existe en BD todavía."""
    return Programa.objects.filter(clave=clave, activo=True).first()


def _privilegios_usuario(request, programa_clave: str) -> list[str]:
    """Lista de claves de privilegios del usuario para el programa en la Responsabilidad activa."""
    responsabilidad = resolver_responsabilidad_activa(request, programa_clave)
    cache = getattr(request, "privilegios", None)
    if cache is None:
        return []
    return cast(list[str], cache.get(programa_clave, responsabilidad))


def _campos_meta(modelo) -> dict:
    """Metadata útil de cada campo del modelo (verbose_name, help_text, max_length)."""
    meta = {}
    for f in modelo._meta.get_fields():
        if not getattr(f, "concrete", False):
            continue
        if f.name in {"id", "fecha_alta", "fecha_modificacion", "creado_por", "modificado_por"}:
            continue
        meta[f.name] = {
            "verbose_name": str(getattr(f, "verbose_name", "") or ""),
            "help_text": str(getattr(f, "help_text", "") or ""),
            "max_length": getattr(f, "max_length", None),
        }
    return meta


# ---------------------------------------------------------------------------
# Tipos de usuario (CRUD estándar — épica 1.25)
# ---------------------------------------------------------------------------


@require_privilegio("SEG_TIPOS_USUARIO_LIST", "CONS")
def tipos_usuario_list(request):
    """Listado de tipos de usuario.

    Renderiza el shell HTML. Los datos los carga el JS de la pantalla
    consumiendo /api/accounts/tipos-usuario/.
    """
    programa = _get_programa("SEG_TIPOS_USUARIO_LIST")
    privilegios = _privilegios_usuario(request, "SEG_TIPOS_USUARIO_LIST")
    return render(
        request,
        "accounts/tipos_usuario/list.html",
        {
            "crumbs": [
                {"label": "Usuarios", "url": None},
                {"label": programa.nombre if programa else "Tipos de usuario", "url": None},
            ],
            "programa": programa,
            "privilegios": privilegios,
            "campos_meta": _campos_meta(TipoUsuario),
        },
    )


# ---------------------------------------------------------------------------
# Usuarios (CRUD con slideover de 2 tabs — épica 1.8)
# ---------------------------------------------------------------------------


@require_privilegio("SEG_USUARIOS_LIST", "CONS")
def usuarios_list(request):
    """Listado de usuarios con slideover de Datos personales / Acceso.

    Renderiza el shell HTML. Los datos los carga el JS consumiendo
    /api/accounts/usuarios/ y sus acciones custom.
    """
    programa = _get_programa("SEG_USUARIOS_LIST")
    privilegios = _privilegios_usuario(request, "SEG_USUARIOS_LIST")
    tipos_usuario = list(
        TipoUsuario.objects.filter(activo=True).values("id", "clave", "nombre", "color")
    )
    dominios_permitidos = get_email_domains_allowed()
    return render(
        request,
        "accounts/usuarios/list.html",
        {
            "crumbs": [
                {"label": "Seguridad", "url": None},
                {"label": programa.nombre if programa else "Usuarios", "url": None},
            ],
            "programa": programa,
            "privilegios": privilegios,
            "campos_meta": _campos_meta(Usuario),
            "tipos_usuario": tipos_usuario,
            "email_domains_allowed": dominios_permitidos,
            "email_domains_csv": ",".join(dominios_permitidos),
            "email_domains_display": ", ".join(f"@{d}" for d in dominios_permitidos),
        },
    )


# ---------------------------------------------------------------------------
# Activación y restablecimiento de password (vistas públicas — épica 1.8-B)
# ---------------------------------------------------------------------------


@never_cache
@csrf_protect
def activar(request, uidb64: str, token: str):
    """Activación inicial de cuenta. Link de invitación enviado al crear el usuario.

    Si el token es válido y la cuenta sigue `pending`, muestra form para que el
    usuario establezca su contraseña. Al éxito: estado→active, login automático,
    redirect al dashboard.
    """
    usuario = validar_token(uidb64, token)
    if usuario is None or usuario.estado != "pending":
        return render(
            request,
            "accounts/link_invalido.html",
            {"motivo": "activacion", "login_url": settings.LOGIN_URL},
            status=400,
        )
    return _procesar_form_password(
        request, usuario, plantilla="accounts/activar.html", login_al_terminar=True
    )


@never_cache
@csrf_protect
def restablecer(request, uidb64: str, token: str):
    """Restablecimiento de password por solicitud del admin (usuario ya activado)."""
    usuario = validar_token(uidb64, token)
    if usuario is None or usuario.estado == "inactive":
        return render(
            request,
            "accounts/link_invalido.html",
            {"motivo": "restablecimiento", "login_url": settings.LOGIN_URL},
            status=400,
        )
    return _procesar_form_password(
        request, usuario, plantilla="accounts/restablecer.html", login_al_terminar=False
    )


def _procesar_form_password(
    request,
    usuario: Usuario,
    plantilla: str,
    login_al_terminar: bool,
    motivo_historial: str | None = None,
    redirect_to: str | None = None,
):
    """Lógica compartida entre activación, restablecimiento y caducidad.

    - `motivo_historial`: si se pasa, se usa al escribir HistorialPassword. Si no,
      se calcula automáticamente (pending→USUARIO_VOLUNTARIO, resto→ADMIN_RESET).
    - `redirect_to`: destino tras el login automático. Default "/".

    Establecer un nuevo password también limpia `intentos_fallidos` y
    `bloqueado_hasta` — si el usuario logra cambiar su contraseña, ya no tiene
    sentido seguir bloqueando intentos previos.
    """
    if request.method == "POST":
        form = EstablecerPasswordForm(usuario, request.POST)
        if form.is_valid():
            form.save()
            update_fields = ["password", "fecha_ultimo_cambio_password"]
            usuario.fecha_ultimo_cambio_password = timezone.now()
            es_activacion = usuario.estado == "pending"
            if es_activacion:
                usuario.estado = "active"
                update_fields.append("estado")
                update_fields.append("is_active")
            if usuario.intentos_fallidos:
                usuario.intentos_fallidos = 0
                update_fields.append("intentos_fallidos")
            if usuario.bloqueado_hasta is not None:
                usuario.bloqueado_hasta = None
                update_fields.append("bloqueado_hasta")
            if usuario.fecha_ultimo_intento_fallido is not None:
                usuario.fecha_ultimo_intento_fallido = None
                update_fields.append("fecha_ultimo_intento_fallido")
            usuario.save(update_fields=update_fields)
            HistorialPassword.objects.create(
                usuario=usuario,
                password_hash=usuario.password,
                motivo_cambio=motivo_historial
                or (
                    HistorialPassword.Motivo.USUARIO_VOLUNTARIO
                    if es_activacion
                    else HistorialPassword.Motivo.ADMIN_RESET
                ),
            )
            if login_al_terminar:
                # auth_login dispara user_logged_in → BitacoraAcceso registra LOGIN_OK
                usuario.backend = "django.contrib.auth.backends.ModelBackend"
                auth_login(request, usuario)
                return redirect(redirect_to or "/")
            return redirect(reverse("accounts:password_restablecida"))
    else:
        form = EstablecerPasswordForm(usuario)
    return render(request, plantilla, {"form": form, "usuario": usuario})


@require_POST
@csrf_protect
@never_cache
def logout(request):
    """Logout propio (no del admin) — dispara `user_logged_out` para que el
    handler de bitácora registre LOGOUT.

    El admin de Django bloquea su `/admin/logout/` para usuarios sin `is_staff`,
    redirigiendo silenciosamente sin ejecutar `auth_logout`. Esta vista funciona
    para cualquier usuario autenticado.
    """
    auth_logout(request)
    return redirect(settings.LOGOUT_REDIRECT_URL)


@never_cache
def password_restablecida(request):
    """Pantalla de confirmación tras restablecer password (no auto-login).
    Le da al usuario un mensaje y un link al login.
    """
    return render(
        request,
        "accounts/password_restablecida.html",
        {"login_url": settings.LOGIN_URL},
    )


# ---------------------------------------------------------------------------
# Login propio + recuperación de contraseña (épica 1.6)
# ---------------------------------------------------------------------------


def _resolver_next(request) -> str:
    """Lee `next` del POST o GET; cae a LOGIN_REDIRECT_URL si no viene o es externo."""
    candidato = request.POST.get("next") or request.GET.get("next")
    if candidato and candidato.startswith("/") and not candidato.startswith("//"):
        return candidato
    return settings.LOGIN_REDIRECT_URL


@never_cache
@csrf_protect
def login_view(request):
    """Pantalla pública de inicio de sesión.

    Reglas:
    - Si el usuario ya está autenticado, redirige al next o LOGIN_REDIRECT_URL.
    - Si el usuario no existe, devuelve mensaje genérico (no revela enumeración)
      y dispara `user_login_failed` para que `BitacoraAcceso` registre el intento.
    - Si el usuario está bloqueado o en estado pending/inactive, mensaje específico
      sin contar el intento como fallido — el bloqueo es por credenciales.
    - Tras N intentos fallidos consecutivos, `registrar_intento_fallido` aplica
      el bloqueo automático según política de Parametros.
    - Si la contraseña caducó, guarda el `id` en sesión y redirige a la vista
      de password caducado (que reusa el flow de establecer contraseña).
    - "Recordarme": si es False, la sesión expira al cerrar el navegador.
    """
    next_url = _resolver_next(request)
    if request.user.is_authenticated:
        return redirect(next_url)

    error: str | None = None
    if request.method == "POST":
        form = LoginForm(request.POST)
        if form.is_valid():
            username = form.cleaned_data["username"]
            password = form.cleaned_data["password"]
            recordarme = form.cleaned_data.get("recordarme", False)

            usuario = Usuario.objects.filter(username=username).first()
            if usuario is None:
                user_login_failed.send(
                    sender=__name__,
                    credentials={"username": username},
                    request=request,
                )
                error = "Usuario o contraseña inválidos."
            elif usuario_esta_bloqueado(usuario):
                restante = usuario.bloqueado_hasta - timezone.now()
                minutos = max(1, int(restante.total_seconds() // 60) + 1)
                error = (
                    "Cuenta bloqueada por demasiados intentos fallidos. "
                    f"Intenta de nuevo en {minutos} minuto{'s' if minutos != 1 else ''}."
                )
            elif usuario.estado == "pending":
                error = (
                    "Tu cuenta aún no se activa. Revisa el correo de invitación o pide "
                    "al administrador que lo reenvíe."
                )
            elif usuario.estado == "inactive":
                error = "Tu cuenta está inactiva. Contacta al administrador."
            else:
                auth_user = authenticate(request, username=username, password=password)
                if auth_user is None:
                    bloqueado_ahora, restantes = registrar_intento_fallido(usuario)
                    if bloqueado_ahora:
                        minutos = get_lockout_duration_min()
                        error = (
                            f"Demasiados intentos fallidos. Tu cuenta queda bloqueada "
                            f"por {minutos} minutos."
                        )
                    elif restantes == 1:
                        error = (
                            "Usuario o contraseña inválidos. "
                            "Es tu último intento antes de que la cuenta quede bloqueada."
                        )
                    elif restantes > 1:
                        error = (
                            f"Usuario o contraseña inválidos. "
                            f"Te quedan {restantes} intentos antes de bloquear la cuenta."
                        )
                    else:
                        error = "Usuario o contraseña inválidos."
                else:
                    reset_intentos(auth_user)
                    if password_caducado(auth_user):
                        request.session[SESSION_KEY_PWD_CADUCADO_USUARIO] = auth_user.id
                        request.session[SESSION_KEY_PWD_CADUCADO_NEXT] = next_url
                        return redirect(reverse("accounts:password_caducado"))
                    if usuario_requiere_mfa(auth_user):
                        sf = obtener_segundo_factor(auth_user)
                        if sf is None or not sf.activo:
                            request.session[SESSION_KEY_ENROLAR_USUARIO] = auth_user.id
                            request.session[SESSION_KEY_ENROLAR_NEXT] = next_url
                            request.session[SESSION_KEY_ENROLAR_RECORDARME] = recordarme
                            return redirect(reverse("accounts:enrolar_mfa"))
                        request.session[SESSION_KEY_MFA_USUARIO] = auth_user.id
                        request.session[SESSION_KEY_MFA_NEXT] = next_url
                        request.session[SESSION_KEY_MFA_RECORDARME] = recordarme
                        return redirect(reverse("accounts:verificar_mfa"))
                    auth_login(request, auth_user)
                    if not recordarme:
                        request.session.set_expiry(0)
                    return redirect(next_url)
    else:
        form = LoginForm()

    return render(
        request,
        "accounts/login.html",
        {"form": form, "error": error, "next": next_url},
    )


@never_cache
@csrf_protect
def recuperar_password_view(request):
    """Pantalla pública de recuperación de contraseña con anti-enumeración.

    Independientemente de si el usuario existe o no, siempre mostramos la
    pantalla "Si tu cuenta existe, te enviamos un correo…". Solo se envía
    correo real si la cuenta existe y no está inactiva. Esto evita que un
    atacante use este formulario para detectar usuarios válidos.
    """
    enviado = False
    if request.method == "POST":
        form = RecuperarPasswordForm(request.POST)
        if form.is_valid():
            valor = form.cleaned_data["usuario_o_correo"]
            if "@" in valor:
                usuario = Usuario.objects.filter(email__iexact=valor).first()
            else:
                usuario = Usuario.objects.filter(username__iexact=valor).first()
            if usuario and usuario.estado != "inactive" and usuario.email:
                enviar_link(usuario, MOTIVO_RESTABLECIMIENTO)
            enviado = True
    else:
        form = RecuperarPasswordForm()

    return render(
        request,
        "accounts/recuperar.html",
        {"form": form, "enviado": enviado, "login_url": settings.LOGIN_URL},
    )


@never_cache
@csrf_protect
def password_caducado_view(request):
    """Pantalla que aparece cuando un login exitoso detecta que el password
    superó su vigencia. El usuario establece una nueva contraseña aquí mismo;
    al guardar, auto-login y redirect al destino original.

    Sesión esperada (puesta por `login_view`):
    - SESSION_KEY_PWD_CADUCADO_USUARIO: id del Usuario.
    - SESSION_KEY_PWD_CADUCADO_NEXT: URL post-login.
    """
    usuario_id = request.session.get(SESSION_KEY_PWD_CADUCADO_USUARIO)
    if not usuario_id:
        return redirect(settings.LOGIN_URL)
    usuario = Usuario.objects.filter(pk=usuario_id, estado="active").first()
    if usuario is None:
        request.session.pop(SESSION_KEY_PWD_CADUCADO_USUARIO, None)
        request.session.pop(SESSION_KEY_PWD_CADUCADO_NEXT, None)
        return redirect(settings.LOGIN_URL)

    next_url = request.session.get(SESSION_KEY_PWD_CADUCADO_NEXT, settings.LOGIN_REDIRECT_URL)
    response = _procesar_form_password(
        request,
        usuario,
        plantilla="accounts/password_caducado.html",
        login_al_terminar=True,
        motivo_historial=HistorialPassword.Motivo.EXPIRACION,
        redirect_to=next_url,
    )
    # Si _procesar_form_password redirigió tras éxito, limpio la sesión temporal.
    if response.status_code in (301, 302):
        request.session.pop(SESSION_KEY_PWD_CADUCADO_USUARIO, None)
        request.session.pop(SESSION_KEY_PWD_CADUCADO_NEXT, None)
    return response


# ---------------------------------------------------------------------------
# Verificación de segundo factor (épica 1.6-B)
# ---------------------------------------------------------------------------


def _limpiar_sesion_mfa(request) -> None:
    for k in (SESSION_KEY_MFA_USUARIO, SESSION_KEY_MFA_NEXT, SESSION_KEY_MFA_RECORDARME):
        request.session.pop(k, None)


def _metodos_disponibles(usuario: Usuario, sf: SegundoFactor) -> list[dict]:
    """Calcula la lista ordenada de métodos MFA disponibles para el usuario.

    Cada elemento: `{"clave": "app|email|backup", "label": str, "descripcion": str}`.
    """
    metodos: list[dict] = []
    if sf.tipo == SegundoFactor.Tipo.TOTP and sf.secret_cifrado:
        metodos.append(
            {
                "clave": "app",
                "label": "Aplicación",
                "descripcion": "Microsoft / Google Authenticator",
            }
        )
    if usuario.email:
        metodos.append(
            {
                "clave": "email",
                "label": "Correo",
                "descripcion": f"Código enviado a {usuario.email}",
            }
        )
    if sf.codigos_backup:
        metodos.append(
            {
                "clave": "backup",
                "label": "Código de respaldo",
                "descripcion": f"Te quedan {len(sf.codigos_backup)} de un solo uso",
            }
        )
    return metodos


@never_cache
@csrf_protect
def verificar_mfa_view(request):
    """Pantalla pública intermedia entre login (usuario+password correctos) y
    dashboard cuando el usuario tiene 2FA activo. Soporta TOTP, OTP por correo
    y códigos de respaldo de un solo uso.

    Sesión esperada (puesta por `login_view`):
    - SESSION_KEY_MFA_USUARIO: id del Usuario que pasó la primera fase.
    - SESSION_KEY_MFA_NEXT: URL post-login.
    - SESSION_KEY_MFA_RECORDARME: bool para `request.session.set_expiry(0)`.

    Acción `reenviar` (POST) re-genera el OTP de email y vuelve a enviarlo
    respetando el cooldown.
    """
    usuario_id = request.session.get(SESSION_KEY_MFA_USUARIO)
    if not usuario_id:
        return redirect(settings.LOGIN_URL)
    usuario = Usuario.objects.filter(pk=usuario_id, estado="active").first()
    if usuario is None:
        _limpiar_sesion_mfa(request)
        return redirect(settings.LOGIN_URL)
    sf = obtener_segundo_factor(usuario)
    if sf is None or not sf.activo:
        _limpiar_sesion_mfa(request)
        return redirect(settings.LOGIN_URL)

    next_url = request.session.get(SESSION_KEY_MFA_NEXT, settings.LOGIN_REDIRECT_URL)
    recordarme = request.session.get(SESSION_KEY_MFA_RECORDARME, False)
    metodos = _metodos_disponibles(usuario, sf)
    metodo_default = metodos[0]["clave"] if metodos else "app"

    error: str | None = None
    info: str | None = None
    metodo_activo = request.POST.get("metodo") or request.GET.get("metodo") or metodo_default

    if request.method == "POST":
        accion = request.POST.get("accion", "verificar")

        if accion == "reenviar":
            if metodo_activo != "email":
                metodo_activo = "email"
            espera = segundos_para_reenvio_email(usuario)
            if espera > 0:
                info = f"Espera {espera} segundos antes de pedir otro código."
            elif enviar_codigo_email(usuario):
                info = "Te enviamos un código nuevo. Revisa tu bandeja de entrada."
            else:
                error = "No pudimos enviar el código. Intenta de nuevo en unos momentos."
        elif mfa_esta_bloqueado(sf):
            restante = sf.bloqueado_hasta - timezone.now()
            minutos = max(1, int(restante.total_seconds() // 60) + 1)
            error = (
                "Verificación bloqueada por demasiados intentos fallidos. "
                f"Intenta de nuevo en {minutos} minuto{'s' if minutos != 1 else ''}."
            )
        else:
            codigo = (request.POST.get("codigo") or "").strip()
            ok = False
            if metodo_activo == "app":
                try:
                    secret = descifrar_secret(sf.secret_cifrado)
                except Exception:
                    secret = ""
                ok = bool(secret) and verificar_totp(secret, codigo)
            elif metodo_activo == "email":
                ok = verificar_codigo_email(usuario, codigo)
            elif metodo_activo == "backup":
                ok = consumir_codigo_backup(sf, codigo)

            if ok:
                reset_intentos_mfa(sf)
                _limpiar_sesion_mfa(request)
                usuario.backend = "django.contrib.auth.backends.ModelBackend"
                auth_login(request, usuario)
                if not recordarme:
                    request.session.set_expiry(0)
                return redirect(next_url)

            bloqueado_ahora, restantes = registrar_intento_mfa_fallido(sf)
            if bloqueado_ahora:
                minutos = get_mfa_lockout_duration_min()
                error = (
                    "Demasiados intentos fallidos. La verificación queda bloqueada "
                    f"por {minutos} minutos."
                )
            elif restantes == 1:
                error = (
                    "Código incorrecto. Es tu último intento antes de bloquear " "la verificación."
                )
            elif restantes > 1:
                error = (
                    f"Código incorrecto. Te quedan {restantes} intentos antes "
                    "de bloquear la verificación."
                )
            else:
                error = "Código incorrecto."
    else:
        # GET: si el método inicial es email, mandamos el primer código.
        if metodo_activo == "email" and segundos_para_reenvio_email(usuario) == 0:
            if enviar_codigo_email(usuario):
                info = f"Te enviamos un código a {usuario.email}."

    contexto = {
        "usuario": usuario,
        "metodos": metodos,
        "metodo_activo": metodo_activo,
        "error": error,
        "info": info,
        "cooldown_email": segundos_para_reenvio_email(usuario) if usuario.email else 0,
        "codigos_backup_restantes": len(sf.codigos_backup or []),
    }
    return render(request, "accounts/verificar_mfa.html", contexto)


# ---------------------------------------------------------------------------
# Enrolamiento de segundo factor (épica 1.6-C)
# ---------------------------------------------------------------------------


def _limpiar_sesion_enrolamiento(request) -> None:
    for k in (
        SESSION_KEY_ENROLAR_USUARIO,
        SESSION_KEY_ENROLAR_NEXT,
        SESSION_KEY_ENROLAR_RECORDARME,
        SESSION_KEY_ENROLAR_BACKUP,
        SESSION_KEY_ENROLAR_METODO,
    ):
        request.session.pop(k, None)


@never_cache
@csrf_protect
def enrolar_mfa_view(request):
    """Pantalla pública de configuración inicial del segundo factor.

    Aparece automáticamente cuando un usuario con login correcto debe MFA
    (TipoUsuario.requiere_mfa o Parametro.MFA_REQUIRED) y aún no tiene un
    SegundoFactor activo (típico: cuenta nueva o admin reseteó el 2FA).

    Pasos navegados como una sola pantalla con condicionales en el template:

    - `choose`: el usuario elige App autenticadora o Correo.
    - `enroll-app`: muestra QR + secret manual + input para código TOTP.
    - `enroll-email`: envía OTP de 6 dígitos y muestra input + reenviar.
    - `done`: muestra los 10 códigos de respaldo recién generados y un botón
      para entrar al sistema.

    Enforcement obligatorio: si el usuario cierra la pestaña y vuelve a
    `/usuarios/login/`, la sesión pre-auth lo trae de vuelta aquí en el
    siguiente login correcto.
    """
    usuario_id = request.session.get(SESSION_KEY_ENROLAR_USUARIO)
    if not usuario_id:
        return redirect(settings.LOGIN_URL)
    usuario = Usuario.objects.filter(pk=usuario_id, estado="active").first()
    if usuario is None:
        _limpiar_sesion_enrolamiento(request)
        return redirect(settings.LOGIN_URL)

    next_url = request.session.get(SESSION_KEY_ENROLAR_NEXT, settings.LOGIN_REDIRECT_URL)
    recordarme = request.session.get(SESSION_KEY_ENROLAR_RECORDARME, False)
    metodo = request.session.get(SESSION_KEY_ENROLAR_METODO)
    backup_codes = request.session.get(SESSION_KEY_ENROLAR_BACKUP)

    error: str | None = None
    info: str | None = None

    if request.method == "POST":
        accion = request.POST.get("accion", "")

        if accion == "elegir_metodo":
            elegido = request.POST.get("metodo")
            if elegido == "app":
                sf = crear_o_actualizar_sf_pendiente(usuario, SegundoFactor.Tipo.TOTP)
                request.session[SESSION_KEY_ENROLAR_METODO] = "app"
                metodo = "app"
                # secret descifrado solo lo pasamos al template del paso enroll-app
                sf._secret_plain_para_qr = descifrar_secret(sf.secret_cifrado)
            elif elegido == "email":
                if not usuario.email:
                    error = "Tu cuenta no tiene correo registrado. Contacta al administrador."
                else:
                    crear_o_actualizar_sf_pendiente(usuario, SegundoFactor.Tipo.EMAIL)
                    request.session[SESSION_KEY_ENROLAR_METODO] = "email"
                    metodo = "email"
                    if enviar_codigo_email(usuario):
                        info = f"Te enviamos un código a {usuario.email}."
                    else:
                        error = "No pudimos enviar el código. Intenta de nuevo."
            else:
                error = "Elige un método válido."

        elif accion == "reenviar" and metodo == "email":
            espera = segundos_para_reenvio_email(usuario)
            if espera > 0:
                info = f"Espera {espera} segundos antes de pedir otro código."
            elif enviar_codigo_email(usuario):
                info = "Te enviamos un código nuevo. Revisa tu bandeja de entrada."
            else:
                error = "No pudimos enviar el código. Intenta de nuevo."

        elif accion == "cambiar_metodo":
            request.session.pop(SESSION_KEY_ENROLAR_METODO, None)
            metodo = None

        elif accion == "verificar":
            codigo = (request.POST.get("codigo") or "").strip()
            sf = obtener_segundo_factor(usuario)
            ok = False
            if sf is None:
                error = "Sesión expirada. Inicia de nuevo."
            elif metodo == "app":
                try:
                    secret = descifrar_secret(sf.secret_cifrado)
                except Exception:
                    secret = ""
                ok = bool(secret) and verificar_totp(secret, codigo)
            elif metodo == "email":
                ok = verificar_codigo_email(usuario, codigo)

            if ok:
                codigos = activar_sf_y_generar_backup(sf)
                request.session[SESSION_KEY_ENROLAR_BACKUP] = codigos
                backup_codes = codigos
            elif not error:
                error = "Código incorrecto. Intenta de nuevo."

        elif accion == "terminar":
            # Solo permitido si hay backup_codes en sesión (paso done)
            if backup_codes and obtener_segundo_factor(usuario):
                _limpiar_sesion_enrolamiento(request)
                usuario.backend = "django.contrib.auth.backends.ModelBackend"
                auth_login(request, usuario)
                if not recordarme:
                    request.session.set_expiry(0)
                return redirect(next_url)
            error = "Termina la configuración antes de continuar."

    # Determina el paso visible: done > enroll-(app|email) > choose.
    if backup_codes:
        paso = "done"
    elif metodo == "app":
        paso = "enroll-app"
    elif metodo == "email":
        paso = "enroll-email"
    else:
        paso = "choose"

    contexto: dict = {
        "usuario": usuario,
        "paso": paso,
        "error": error,
        "info": info,
        "backup_codes": backup_codes,
        "cooldown_email": segundos_para_reenvio_email(usuario) if usuario.email else 0,
    }

    # Si estamos en enroll-app, hay que generar QR + secret manual.
    if paso == "enroll-app":
        sf = obtener_segundo_factor(usuario)
        if sf and sf.tipo == SegundoFactor.Tipo.TOTP:
            try:
                secret_plain = descifrar_secret(sf.secret_cifrado)
            except Exception:
                secret_plain = ""
            if secret_plain:
                uri = generar_otpauth_uri(usuario, secret_plain)
                contexto["qr_svg"] = generar_qr_svg(uri)
                contexto["secret_plain"] = secret_plain

    return render(request, "accounts/enrolar_mfa.html", contexto)
