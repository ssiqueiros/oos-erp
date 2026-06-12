import { apiGet, apiPatch, apiPost } from "../../api.js";

const API_URL = "/api/accounts/usuarios/";

// ---------------------------------------------------------------------------
// Iconos inline (botones del grid + state cards dinámicas)
// ---------------------------------------------------------------------------
const ICON_SVG = (path, size = 14) =>
    `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" ` +
    `stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${path}</svg>`;

const ICON_EDIT = ICON_SVG(
    '<path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/>' +
    '<path d="m18.5 2.5 3 3L12 16l-4 1 1-4 9.5-9.5Z"/>'
);
const ICON_X = ICON_SVG('<path d="m6 6 12 12M18 6 6 18"/>');
const ICON_TRASH = ICON_SVG(
    '<path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/>' +
    '<path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>'
);
const ICON_CHECK = ICON_SVG('<path d="M20 6 9 17l-5-5"/>');
const ICON_MAIL = ICON_SVG('<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>');
const ICON_REFRESH = ICON_SVG(
    '<path d="M4 12a8 8 0 0 1 13.7-5.7L21 9m0-5v5h-5"/>' +
    '<path d="M20 12a8 8 0 0 1-13.7 5.7L3 15m0 5v-5h5"/>'
);

const ESTADO_LABEL = { active: "Activo", pending: "Pendiente", inactive: "Inactivo" };
const ESTADO_CLASS = { active: "estado-badge--active", pending: "estado-badge--pending", inactive: "estado-badge--inactive" };

// Dominios permitidos pasados desde el backend (Parametro EMAIL_DOMAINS_ALLOWED).
// Si falta el data-attr o está vacío, fallback a oos.mx.
const EMAIL_DOMAINS_ALLOWED = (() => {
    const panelEl = document.getElementById("usr-panel");
    const csv = (panelEl && panelEl.dataset.emailDomains) || "oos.mx";
    return csv.split(",").map(d => d.trim().toLowerCase()).filter(Boolean);
})();

function emailDominioPermitido(email) {
    const m = /@([^@\s]+)$/.exec(String(email || "").trim().toLowerCase());
    if (!m) return false;
    return EMAIL_DOMAINS_ALLOWED.includes(m[1]);
}

function dominiosDisplay() {
    return EMAIL_DOMAINS_ALLOWED.map(d => `@${d}`).join(", ");
}

const CSRF_TOKEN = (() => {
    const el = document.querySelector('[name=csrfmiddlewaretoken]');
    return el ? el.value : '';
})();

// ---------------------------------------------------------------------------
// Refs del DOM
// ---------------------------------------------------------------------------
const incluirInactivosCheck = document.getElementById("usr-incluir-inactivos");
const refreshBtn = document.getElementById("usr-refresh");
const exportBtn = document.getElementById("usr-export");
const btnNuevo = document.getElementById("usr-btn-nuevo");
const counterValue = document.getElementById("usr-counter-value");

// Slide panel
const panel = document.getElementById("usr-panel");
const panelBackdrop = document.getElementById("usr-panel-backdrop");
const panelTitle = document.getElementById("usr-panel-title");
const panelSubtitle = document.getElementById("usr-panel-subtitle");
const panelForm = document.getElementById("usr-panel-form");
const panelClose = document.getElementById("usr-panel-close");
const panelCancel = document.getElementById("usr-panel-cancel");
const panelSubmit = document.getElementById("usr-panel-submit");
const panelDelete = document.getElementById("usr-panel-delete");
const panelGlobalError = document.getElementById("usr-panel-global-error");

// Privilegios del usuario (ver DESIGN_SYSTEM §11).
const PUEDE_ALTA = panel.dataset.puedeAlta === "1";
const PUEDE_MOD = panel.dataset.puedeMod === "1";
const PUEDE_DEL = panel.dataset.puedeDel === "1";

// Tabs
const tabDatos = document.getElementById("usr-tab-datos");
const tabAcceso = document.getElementById("usr-tab-acceso");
const panelDatos = document.getElementById("usr-panel-datos");
const panelAcceso = document.getElementById("usr-panel-acceso");

// Inputs Datos personales
const inputFirstName = document.getElementById("usr-panel-first_name");
const inputLastName = document.getElementById("usr-panel-last_name");
const inputEmail = document.getElementById("usr-panel-email");
const inputCelular = document.getElementById("usr-panel-celular");
const inputTipoUsuario = document.getElementById("usr-panel-tipo_usuario");
const inputClaveEmp = document.getElementById("usr-panel-clave_empleado");
const inputFoto = document.getElementById("usr-panel-foto");
const photoPreview = document.getElementById("usr-photo-preview");
const photoInitials = document.getElementById("usr-photo-initials");
const photoRemoveBtn = document.getElementById("usr-photo-remove");
const metaContainer = document.getElementById("usr-panel-meta");
const metaAlta = document.getElementById("usr-meta-alta");
const metaLastLogin = document.getElementById("usr-meta-last-login");

// Inputs Acceso
const inputUsername = document.getElementById("usr-panel-username");
const estadoBadge = document.getElementById("usr-estado-badge");
const accessState = document.getElementById("usr-access-state");
const accessTitle = document.getElementById("usr-access-title");
const accessSub = document.getElementById("usr-access-sub");
const accessActions = document.getElementById("usr-access-actions");
const accessIcon = accessState.querySelector(".access-state__icon");
const twoFaSub = document.getElementById("usr-2fa-sub");
const twoFaActions = document.getElementById("usr-2fa-actions");
const twoFaBadge = document.getElementById("usr-2fa-badge");

// Modales
const motivoModal = document.getElementById("usr-motivo-modal");
const motivoTitle = document.getElementById("usr-motivo-title");
const motivoText = document.getElementById("usr-motivo-text");
const motivoInput = document.getElementById("usr-motivo-input");
const motivoBtn = document.getElementById("usr-motivo-btn");
const motivoError = document.getElementById("usr-motivo-error");
const infoModal = document.getElementById("usr-info-modal");
const infoTitle = document.getElementById("usr-info-title");
const infoText = document.getElementById("usr-info-text");

const state = {
    panelPk: null,
    currentTab: "datos",
    fotoFileNueva: null,
    fotoActualUrl: null,
    quitarFoto: false,
    usuario: null,        // registro completo cargado en edición
    pendingAction: null,  // {kind, prompt, requireMotivo}
};

let gridRef = null;
let puedeModRef = false;
let puedeDelRef = false;

// ---------------------------------------------------------------------------
// Utilidades
// ---------------------------------------------------------------------------
function escapeHtml(value) {
    if (value === null || value === undefined) return "";
    return String(value)
        .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

// Solo permite URLs locales (/), http(s), o data:image/. Bloquea javascript:
// y otros esquemas peligrosos como defensa en profundidad por si la URL llega
// contaminada desde la API.
function safeImageUrl(url) {
    if (!url) return "";
    const trimmed = String(url).trim();
    if (/^(\/|https?:\/\/|data:image\/)/i.test(trimmed)) return escapeHtml(trimmed);
    return "";
}

function slugify(text) {
    if (!text) return "datos";
    return text.normalize("NFD").replace(/[̀-ͯ]/g, "")
        .toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
}

function exportFileName(programaNombre) {
    const slug = slugify(programaNombre);
    const fecha = new Date().toISOString().slice(0, 10);
    return `OOS_${slug}_${fecha}`;
}

function actualizarContador(n) {
    counterValue.textContent = new Intl.NumberFormat("es-MX").format(n);
}

function iniciales(firstName, lastName, username) {
    const f = (firstName || "").trim();
    const l = (lastName || "").trim();
    if (f || l) return ((f[0] || "") + (l[0] || "")).toUpperCase();
    return (username || "?").slice(0, 1).toUpperCase();
}

// Hash determinístico → 0..5 (6 hues del avatar global). Mismo username
// siempre produce mismo color para que sea visualmente reconocible.
function hueFromString(str) {
    const s = String(str || "");
    let h = 0;
    for (let i = 0; i < s.length; i++) h = ((h << 5) - h + s.charCodeAt(i)) | 0;
    return Math.abs(h) % 6;
}

function nombreCompleto(reg) {
    const partes = [reg.first_name, reg.last_name].map(s => (s || "").trim()).filter(Boolean);
    return partes.length ? partes.join(" ") : (reg.username || "—");
}

function fechaHumana(iso) {
    if (!iso) return "—";
    try {
        const d = new Date(iso);
        if (Number.isNaN(d.getTime())) return iso;
        return new Intl.DateTimeFormat("es-MX", {
            year: "numeric", month: "short", day: "2-digit",
            hour: "2-digit", minute: "2-digit", hour12: false,
        }).format(d);
    } catch { return iso; }
}

function tipoBadgeClass(color) {
    return color ? `tipo-badge tipo-badge--${color}` : "tipo-badge";
}

function estadoBadgeClass(estado) {
    return `estado-badge ${ESTADO_CLASS[estado] || ""}`.trim();
}

// ---------------------------------------------------------------------------
// Carga de datos del grid
// ---------------------------------------------------------------------------
async function cargarDatos() {
    if (!gridRef) return;
    try {
        const params = new URLSearchParams();
        params.set("page_size", "10000");
        if (!incluirInactivosCheck.checked) {
            params.set("excluir_inactivos", "true");
        }
        const data = await apiGet(`${API_URL}?${params.toString()}`);
        const items = data.results || [];
        actualizarContador(data.count || items.length);
        gridRef.dataSource = new window.Smart.DataAdapter({
            dataSource: items,
            dataFields: [
                { name: "id", dataType: "number" },
                { name: "username", dataType: "string" },
                { name: "first_name", dataType: "string" },
                { name: "last_name", dataType: "string" },
                { name: "nombre_completo", dataType: "string" },
                { name: "email", dataType: "string" },
                { name: "clave_empleado", dataType: "string" },
                { name: "foto", dataType: "string" },
                { name: "tipo_usuario_clave", dataType: "string" },
                { name: "tipo_usuario_color", dataType: "string" },
                { name: "estado", dataType: "string" },
                { name: "last_login", dataType: "string" },
                { name: "tiene_2fa", dataType: "boolean" },
            ],
        });
    } catch (e) {
        console.error("Error cargando usuarios:", e);
        actualizarContador(0);
    }
}

// ---------------------------------------------------------------------------
// Tabs
// ---------------------------------------------------------------------------
function setTab(name) {
    state.currentTab = name;
    tabDatos.classList.toggle("tab--active", name === "datos");
    tabDatos.setAttribute("aria-selected", String(name === "datos"));
    tabAcceso.classList.toggle("tab--active", name === "acceso");
    tabAcceso.setAttribute("aria-selected", String(name === "acceso"));
    panelDatos.classList.toggle("tab-panel--active", name === "datos");
    panelDatos.hidden = name !== "datos";
    panelAcceso.classList.toggle("tab-panel--active", name === "acceso");
    panelAcceso.hidden = name !== "acceso";
}

tabDatos.addEventListener("click", () => setTab("datos"));
tabAcceso.addEventListener("click", () => setTab("acceso"));

// Helper: aplica gate de privilegio a un botón dinámico del tab Acceso o 2FA.
// `privReq` ∈ {"MOD","DEL"}; usado por las acciones de ciclo de vida según el
// mapa de la épica (DESIGN_SYSTEM §11). Llamar después de crear el botón.
function gateAccionAcceso(btn, privReq) {
    const tiene = privReq === "DEL" ? PUEDE_DEL : PUEDE_MOD;
    btn.disabled = !tiene;
    if (!tiene) btn.title = `Requiere privilegio ${privReq}`;
}

// ---------------------------------------------------------------------------
// State card del Tab Acceso (cambia por estado)
// ---------------------------------------------------------------------------
function renderEstadoCard(isNew, reg) {
    const estado = isNew ? "pending" : (reg.estado || "pending");
    accessIcon.className = `access-state__icon access-state__icon--${estado}`;
    accessIcon.innerHTML = (estado === "active") ? ICON_CHECK
        : (estado === "inactive") ? ICON_X
        : ICON_MAIL;

    if (isNew) {
        accessTitle.textContent = "Pendiente de activación al guardar";
        accessSub.innerHTML = `Se enviará un correo de activación a ` +
            `<strong>${escapeHtml(inputEmail.value || "el correo registrado")}</strong> ` +
            `para que el usuario establezca su contraseña. El estatus cambiará a Activo automáticamente.`;
        accessActions.innerHTML = "";
        estadoBadge.hidden = true;
        return;
    }

    estadoBadge.hidden = false;
    estadoBadge.textContent = ESTADO_LABEL[estado] || estado;
    estadoBadge.className = estadoBadgeClass(estado);

    if (estado === "pending") {
        accessTitle.textContent = "Esperando activación";
        const enviado = reg.fecha_link_activacion ? fechaHumana(reg.fecha_link_activacion) : "—";
        accessSub.innerHTML = `Se envió el link a <strong>${escapeHtml(reg.email)}</strong> el ` +
            `<span class="mono">${escapeHtml(enviado)}</span>. ` +
            `El usuario aún no ha establecido su contraseña.`;
        accessActions.innerHTML = "";
        const btnReenviar = document.createElement("button");
        btnReenviar.type = "button";
        btnReenviar.className = "btn btn--primary btn--sm";
        btnReenviar.innerHTML = `<span class="btn__icon">${ICON_MAIL}</span><span>Reenviar link de activación</span>`;
        btnReenviar.addEventListener("click", () => abrirInfoModal({
            kind: "reenviar",
            title: "Reenviar link de activación",
            text: `Se enviará nuevamente el link a <strong>${escapeHtml(reg.email)}</strong>. El link anterior dejará de ser válido.`,
        }));
        gateAccionAcceso(btnReenviar, "MOD");
        accessActions.appendChild(btnReenviar);

        const btnCancelar = document.createElement("button");
        btnCancelar.type = "button";
        btnCancelar.className = "btn btn--ghost btn--sm";
        btnCancelar.innerHTML = `<span class="btn__icon">${ICON_X}</span><span>Cancelar invitación</span>`;
        btnCancelar.addEventListener("click", () => abrirMotivoModal({
            kind: "cancelar_invitacion",
            title: "Cancelar invitación",
            text: `El link enviado a <strong>${escapeHtml(reg.email)}</strong> dejará de funcionar y la cuenta pasará a Inactiva. Tendrás que reenviar un link nuevo para activarla.`,
        }));
        gateAccionAcceso(btnCancelar, "DEL");
        accessActions.appendChild(btnCancelar);
        return;
    }

    if (estado === "active") {
        accessTitle.textContent = "Cuenta activa";
        const desde = reg.last_login ? fechaHumana(reg.last_login) : "—";
        accessSub.innerHTML = `Última conexión: <span class="mono">${escapeHtml(desde)}</span>. ` +
            `El usuario gestiona su propia contraseña.`;
        accessActions.innerHTML = "";

        const btnReset = document.createElement("button");
        btnReset.type = "button";
        btnReset.className = "btn btn--secondary btn--sm";
        btnReset.innerHTML = `<span class="btn__icon">${ICON_REFRESH}</span><span>Enviar correo para restablecer contraseña</span>`;
        btnReset.addEventListener("click", () => abrirInfoModal({
            kind: "reset_password",
            title: "Restablecer contraseña",
            text: `Se enviará a <strong>${escapeHtml(reg.email)}</strong> un correo con un link para restablecer su contraseña. El link expira en 1 hora.`,
        }));
        gateAccionAcceso(btnReset, "MOD");
        accessActions.appendChild(btnReset);

        const btnInact = document.createElement("button");
        btnInact.type = "button";
        btnInact.className = "btn btn--danger btn--sm";
        btnInact.innerHTML = `<span class="btn__icon">${ICON_X}</span><span>Inactivar cuenta</span>`;
        btnInact.addEventListener("click", () => abrirMotivoModal({
            kind: "inactivar",
            title: "Inactivar cuenta",
            text: `Al inactivar a <strong>${escapeHtml(nombreCompleto(reg))}</strong>, no podrá iniciar sesión y sus permisos quedan suspendidos. Esta acción queda registrada en bitácora.`,
        }));
        gateAccionAcceso(btnInact, "DEL");
        accessActions.appendChild(btnInact);
        return;
    }

    // inactive
    accessTitle.textContent = "Cuenta inactiva";
    accessSub.innerHTML = `El usuario no puede iniciar sesión. Al reactivar se enviará un nuevo link de activación.`;
    accessActions.innerHTML = "";
    const btnReact = document.createElement("button");
    btnReact.type = "button";
    btnReact.className = "btn btn--primary btn--sm";
    btnReact.innerHTML = `<span class="btn__icon">${ICON_CHECK}</span><span>Reactivar y reenviar link</span>`;
    btnReact.addEventListener("click", () => abrirInfoModal({
        kind: "reactivar",
        title: "Reactivar cuenta",
        text: `Se reactivará la cuenta y se enviará un nuevo link de activación a <strong>${escapeHtml(reg.email)}</strong>.`,
    }));
    gateAccionAcceso(btnReact, "MOD");
    accessActions.appendChild(btnReact);
}

function render2FaSection(isNew, reg) {
    if (isNew || !reg) {
        twoFaSub.textContent = "El usuario configurará su segundo factor en su próximo inicio de sesión.";
        twoFaActions.innerHTML = "";
        twoFaBadge.textContent = "Sin configurar";
        twoFaBadge.className = "estado-badge estado-badge--inactive";
        return;
    }
    if (reg.tiene_2fa) {
        twoFaSub.textContent = "El usuario tiene configurado un segundo factor. Si lo perdió, resetea para que configure uno nuevo en su próximo inicio de sesión.";
        twoFaBadge.textContent = "Activo";
        twoFaBadge.className = "estado-badge estado-badge--active";
        twoFaActions.innerHTML = "";
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn--secondary btn--sm";
        btn.innerHTML = `<span class="btn__icon">${ICON_REFRESH}</span><span>Resetear 2FA</span>`;
        btn.addEventListener("click", () => abrirMotivoModal({
            kind: "resetear_2fa",
            title: "Resetear 2FA",
            text: `Se eliminará el segundo factor de <strong>${escapeHtml(nombreCompleto(reg))}</strong>. En su próximo inicio de sesión se le pedirá configurar uno nuevo. Esta acción queda en bitácora.`,
        }));
        gateAccionAcceso(btn, "MOD");
        twoFaActions.appendChild(btn);
    } else {
        twoFaSub.textContent = "El usuario aún no ha configurado un segundo factor. Lo hará en su próximo inicio de sesión.";
        twoFaBadge.textContent = "Sin configurar";
        twoFaBadge.className = "estado-badge estado-badge--inactive";
        twoFaActions.innerHTML = "";
    }
}

// ---------------------------------------------------------------------------
// Foto: preview y validación
// ---------------------------------------------------------------------------
function setPhotoPreview(srcOrInitials, isUrl, hueSeed = "") {
    if (isUrl && srcOrInitials) {
        const safe = (/^blob:/i.test(srcOrInitials)) ? srcOrInitials : safeImageUrl(srcOrInitials);
        if (safe) {
            photoPreview.removeAttribute("data-hue");
            photoPreview.innerHTML = `<img src="${safe}" alt="">`;
            return;
        }
    }
    const seed = hueSeed || srcOrInitials || "";
    if (seed) photoPreview.setAttribute("data-hue", String(hueFromString(seed)));
    else photoPreview.removeAttribute("data-hue");
    photoPreview.innerHTML = `<span class="user-photo__initials">${escapeHtml(srcOrInitials || "?")}</span>`;
}

function actualizarPreviewIniciales() {
    if (state.fotoFileNueva || (state.fotoActualUrl && !state.quitarFoto)) return;
    const ini = iniciales(inputFirstName.value, inputLastName.value, inputUsername.value);
    const seed = (inputUsername.value || inputEmail.value || ini || "").trim();
    setPhotoPreview(ini, false, seed);
}

inputFoto.addEventListener("change", () => {
    setFieldError("foto", "");
    const file = inputFoto.files[0];
    if (!file) return;
    // Validación tipo
    if (!/^image\/(jpeg|png)$/i.test(file.type)) {
        setFieldError("foto", "Solo se permiten archivos JPG o PNG.");
        inputFoto.value = "";
        return;
    }
    // Validación tamaño
    if (file.size > 2 * 1024 * 1024) {
        setFieldError("foto", "La foto no debe exceder 2 MB.");
        inputFoto.value = "";
        return;
    }
    // Validación dimensiones mínimas
    const img = new Image();
    const objectUrl = URL.createObjectURL(file);
    img.onload = () => {
        if (img.naturalWidth < 200 || img.naturalHeight < 200) {
            setFieldError("foto", "La foto debe ser de al menos 200×200 píxeles.");
            inputFoto.value = "";
            URL.revokeObjectURL(objectUrl);
            return;
        }
        state.fotoFileNueva = file;
        state.quitarFoto = false;
        setPhotoPreview(objectUrl, true);
        photoRemoveBtn.hidden = false;
    };
    img.onerror = () => {
        setFieldError("foto", "No se pudo leer la imagen.");
        inputFoto.value = "";
        URL.revokeObjectURL(objectUrl);
    };
    img.src = objectUrl;
});

photoRemoveBtn.addEventListener("click", () => {
    state.fotoFileNueva = null;
    state.quitarFoto = true;
    inputFoto.value = "";
    photoRemoveBtn.hidden = true;
    actualizarPreviewIniciales();
});

// ---------------------------------------------------------------------------
// Errores en el form
// ---------------------------------------------------------------------------
function setFieldError(field, message) {
    const errorEl = document.getElementById(`usr-panel-${field}-error`);
    const inputEl = document.getElementById(`usr-panel-${field}`);
    if (errorEl) {
        if (message) { errorEl.textContent = message; errorEl.hidden = false; }
        else { errorEl.hidden = true; errorEl.textContent = ""; }
    }
    if (inputEl) {
        const row = inputEl.closest(".form-row");
        if (row) row.classList.toggle("has-error", Boolean(message));
    }
}

function limpiarErrores() {
    [
        "first_name", "last_name", "email", "celular", "tipo_usuario",
        "clave_empleado", "foto", "username",
    ].forEach(f => setFieldError(f, ""));
    panelGlobalError.hidden = true;
    panelGlobalError.textContent = "";
}

function mostrarErrorGlobal(msg) {
    panelGlobalError.textContent = msg;
    panelGlobalError.hidden = false;
}

function aplicarErroresDRF(errors) {
    if (typeof errors !== "object" || errors === null) {
        mostrarErrorGlobal("Error al guardar.");
        return;
    }
    if (errors.detail) { mostrarErrorGlobal(errors.detail); return; }
    if (errors.non_field_errors) {
        mostrarErrorGlobal(errors.non_field_errors.join(" "));
    }
    const fields = [
        "first_name", "last_name", "email", "celular", "tipo_usuario",
        "clave_empleado", "foto", "username", "estado",
    ];
    let activarTabAcceso = false;
    for (const f of fields) {
        if (errors[f]) {
            const msg = Array.isArray(errors[f]) ? errors[f].join(" ") : String(errors[f]);
            setFieldError(f, msg);
            if (f === "username") activarTabAcceso = true;
        }
    }
    if (activarTabAcceso) setTab("acceso");
}

// ---------------------------------------------------------------------------
// Slide panel
// ---------------------------------------------------------------------------
function resetForm() {
    inputFirstName.value = "";
    inputLastName.value = "";
    inputEmail.value = "";
    inputCelular.value = "";
    inputTipoUsuario.value = "";
    inputClaveEmp.value = "";
    inputUsername.value = "";
    inputFoto.value = "";
    state.fotoFileNueva = null;
    state.fotoActualUrl = null;
    state.quitarFoto = false;
    photoRemoveBtn.hidden = true;
    setPhotoPreview("?", false);
    metaContainer.hidden = true;
    metaAlta.textContent = "—";
    metaLastLogin.textContent = "—";
    estadoBadge.hidden = true;
    state.usuario = null;
}

function poblarForm(reg) {
    inputFirstName.value = reg.first_name || "";
    inputLastName.value = reg.last_name || "";
    inputEmail.value = reg.email || "";
    inputCelular.value = reg.celular || "";
    inputTipoUsuario.value = reg.tipo_usuario || "";
    inputClaveEmp.value = reg.clave_empleado || "";
    inputUsername.value = reg.username || "";
    state.fotoActualUrl = reg.foto || null;
    state.fotoFileNueva = null;
    state.quitarFoto = false;
    if (state.fotoActualUrl) {
        setPhotoPreview(state.fotoActualUrl, true);
        photoRemoveBtn.hidden = false;
    } else {
        actualizarPreviewIniciales();
        photoRemoveBtn.hidden = true;
    }
    metaContainer.hidden = false;
    metaAlta.textContent = reg.fecha_alta ? fechaHumana(reg.fecha_alta) : "—";
    metaLastLogin.textContent = reg.last_login ? fechaHumana(reg.last_login) : "Nunca";
    state.usuario = reg;
}

function abrirPanel({ modo, registro = null, cargando = false }) {
    limpiarErrores();
    state.panelPk = registro ? registro.id : null;
    panelForm.dataset.pk = state.panelPk || "";

    if (modo === "edit") {
        if (cargando || !registro) {
            panelTitle.textContent = "Cargando…";
            panelSubtitle.textContent = "";
            resetForm();
            renderEstadoCard(true, null);
            render2FaSection(true, null);
            panel.setAttribute("data-loading", "true");
            if (panelDelete) panelDelete.hidden = true;
        } else {
            panelTitle.textContent = nombreCompleto(registro);
            panelSubtitle.textContent = `@${registro.username} · ${registro.email}`;
            poblarForm(registro);
            renderEstadoCard(false, registro);
            render2FaSection(false, registro);
            panel.removeAttribute("data-loading");
            if (panelDelete) {
                // Si ya está inactivo, oculto el basurero (no hay acción de inactivar redundante).
                panelDelete.hidden = registro.estado === "inactive";
                panelDelete.dataset.id = registro.id;
                panelDelete.dataset.label = nombreCompleto(registro);
            }
        }
    } else {
        panelTitle.textContent = "Nuevo usuario";
        panelSubtitle.textContent = "Crea una cuenta de OOS Sistemas";
        resetForm();
        renderEstadoCard(true, null);
        render2FaSection(true, null);
        panel.removeAttribute("data-loading");
        if (panelDelete) panelDelete.hidden = true;
    }

    panelSubmit.textContent = "Guardar";
    setTab("datos");
    aplicarEstadoPanel(modo);

    if (panel.getAttribute("data-open") === "true") {
        if (!cargando) inputFirstName.focus();
        return;
    }
    panel.hidden = false;
    panelBackdrop.hidden = false;
    requestAnimationFrame(() => {
        panel.setAttribute("data-open", "true");
        panelBackdrop.setAttribute("data-open", "true");
        if (!cargando) inputFirstName.focus();
    });
}

// Aplica estados deshabilitado/readonly según privilegios y modo (DESIGN_SYSTEM §11).
// Cubre inputs, select, file upload (foto), botones Cambiar foto / Quitar foto.
// Las acciones del tab Acceso (Reenviar link, Restablecer, Inactivar, etc.) se
// renderizan dinámicamente con su propio gate por privilegio en renderAccessState
// y renderTwoFa.
function aplicarEstadoPanel(modo) {
    const editable = modo === "new" ? PUEDE_ALTA : PUEDE_MOD;
    const claveRequerida = modo === "new" ? "ALTA" : "MOD";
    const tooltip = editable ? "" : `Requiere privilegio ${claveRequerida}`;

    panelForm.querySelectorAll("input, textarea, select").forEach((el) => {
        if (el.type === "checkbox" || el.type === "radio" || el.tagName === "SELECT") {
            el.disabled = !editable;
        } else if (el.type === "file") {
            el.disabled = !editable;
        } else if (el.type !== "hidden") {
            el.readOnly = !editable;
        }
    });

    // Foto: botones Cambiar/Quitar viven fuera de inputs estándar.
    if (photoRemoveBtn) {
        photoRemoveBtn.disabled = !editable;
        photoRemoveBtn.title = editable ? "Quitar foto" : tooltip;
    }
    const photoLabel = panelForm.querySelector('label[for="usr-panel-foto"]');
    if (photoLabel) {
        if (editable) {
            photoLabel.classList.remove("is-disabled");
            photoLabel.title = "";
        } else {
            photoLabel.classList.add("is-disabled");
            photoLabel.title = tooltip;
        }
    }

    panelSubmit.disabled = !editable;
    panelSubmit.title = tooltip;
}

function cerrarPanel() {
    panel.removeAttribute("data-open");
    panelBackdrop.removeAttribute("data-open");
    setTimeout(() => { panel.hidden = true; panelBackdrop.hidden = true; }, 250);
    state.panelPk = null;
    state.usuario = null;
}

async function abrirPanelEditar(id) {
    abrirPanel({ modo: "edit", cargando: true });
    try {
        const registro = await apiGet(`${API_URL}${id}/`);
        abrirPanel({ modo: "edit", registro });
    } catch (e) {
        cerrarPanel();
        alert(`No se pudo cargar el usuario: ${e.message}`);
    }
}

// Auto-actualizar iniciales mientras se escribe nombre/apellido
inputFirstName.addEventListener("input", actualizarPreviewIniciales);
inputLastName.addEventListener("input", actualizarPreviewIniciales);
inputUsername.addEventListener("input", () => {
    inputUsername.value = inputUsername.value.toLowerCase().replace(/[^a-z0-9._-]/g, "");
    actualizarPreviewIniciales();
    if (inputUsername.value.length >= 3) setFieldError("username", "");
});
inputEmail.addEventListener("input", () => {
    if (emailDominioPermitido(inputEmail.value)) setFieldError("email", "");
});
inputClaveEmp.addEventListener("input", () => {
    inputClaveEmp.value = inputClaveEmp.value.toUpperCase().replace(/\s+/g, "");
});
inputTipoUsuario.addEventListener("change", () => {
    if (inputTipoUsuario.value) setFieldError("tipo_usuario", "");
});

// ---------------------------------------------------------------------------
// Submit del form principal — crea o actualiza usuario
// ---------------------------------------------------------------------------
async function enviarConArchivo(url, method, payload, file, quitar) {
    const fd = new FormData();
    for (const [k, v] of Object.entries(payload)) {
        if (v === null || v === undefined) {
            if (k === "tipo_usuario") fd.append(k, "");
            continue;
        }
        fd.append(k, v);
    }
    if (file) fd.append("foto", file);
    else if (quitar) fd.append("foto", "");
    const response = await fetch(url, {
        method,
        credentials: "same-origin",
        headers: { "X-CSRFToken": CSRF_TOKEN, Accept: "application/json" },
        body: fd,
    });
    if (response.ok) {
        if (response.status === 204) return null;
        return response.json();
    }
    let body = null;
    try { body = await response.json(); } catch (_) { /* sin JSON */ }
    const err = new Error(`${method} ${url} → ${response.status}`);
    err.body = body;
    err.status = response.status;
    throw err;
}

panelForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    // Guard por privilegio (DESIGN_SYSTEM §11).
    const tienePrivilegio = state.panelPk ? PUEDE_MOD : PUEDE_ALTA;
    if (!tienePrivilegio) {
        panelGlobalError.textContent = state.panelPk
            ? "No tienes privilegio MOD para guardar cambios."
            : "No tienes privilegio ALTA para crear registros.";
        panelGlobalError.hidden = false;
        return;
    }
    limpiarErrores();

    const firstName = inputFirstName.value.trim();
    const lastName = inputLastName.value.trim();
    const email = inputEmail.value.trim().toLowerCase();
    const celular = inputCelular.value.trim();
    const tipoUsuario = inputTipoUsuario.value || "";
    const claveEmp = inputClaveEmp.value.trim();
    const username = inputUsername.value.trim().toLowerCase();

    // Validaciones cliente básicas
    let valido = true;
    let primerErrorTab = null;
    if (!firstName) { setFieldError("first_name", "El nombre es obligatorio."); valido = false; primerErrorTab = primerErrorTab || "datos"; }
    if (!lastName) { setFieldError("last_name", "Los apellidos son obligatorios."); valido = false; primerErrorTab = primerErrorTab || "datos"; }
    if (!emailDominioPermitido(email)) { setFieldError("email", `El correo debe ser de alguno de estos dominios: ${dominiosDisplay()}.`); valido = false; primerErrorTab = primerErrorTab || "datos"; }
    if (!tipoUsuario) { setFieldError("tipo_usuario", "El tipo de usuario es obligatorio."); valido = false; primerErrorTab = primerErrorTab || "datos"; }
    if (!username) { setFieldError("username", "El usuario (login) es obligatorio."); valido = false; primerErrorTab = primerErrorTab || "acceso"; }
    else if (username.length < 3) { setFieldError("username", "Mínimo 3 caracteres."); valido = false; primerErrorTab = primerErrorTab || "acceso"; }
    if (!valido) { if (primerErrorTab) setTab(primerErrorTab); return; }

    const payload = {
        first_name: firstName,
        last_name: lastName,
        email,
        celular,
        clave_empleado: claveEmp || "",
        username,
    };
    if (tipoUsuario) payload.tipo_usuario = tipoUsuario;

    panelSubmit.disabled = true;
    const textoOriginal = panelSubmit.textContent;
    panelSubmit.textContent = "Guardando…";

    try {
        const tieneArchivoNuevo = Boolean(state.fotoFileNueva);
        const necesitaMultipart = tieneArchivoNuevo || state.quitarFoto;

        let resultado;
        if (state.panelPk) {
            const url = `${API_URL}${state.panelPk}/`;
            resultado = necesitaMultipart
                ? await enviarConArchivo(url, "PATCH", payload, state.fotoFileNueva, state.quitarFoto)
                : await apiPatch(url, payload);
        } else {
            resultado = necesitaMultipart
                ? await enviarConArchivo(API_URL, "POST", payload, state.fotoFileNueva, false)
                : await apiPost(API_URL, payload);
        }
        cerrarPanel();
        await cargarDatos();
        return resultado;
    } catch (err) {
        if (err.body) aplicarErroresDRF(err.body);
        else mostrarErrorGlobal(err.message || "Error al guardar.");
    } finally {
        panelSubmit.disabled = false;
        panelSubmit.textContent = textoOriginal;
    }
});

panelClose.addEventListener("click", cerrarPanel);
panelCancel.addEventListener("click", cerrarPanel);

if (panelDelete) {
    panelDelete.addEventListener("click", () => {
        const label = panelDelete.dataset.label || "este usuario";
        abrirMotivoModal({
            kind: "inactivar",
            title: "Inactivar cuenta",
            text: `Al inactivar a <strong>${escapeHtml(label)}</strong>, no podrá iniciar sesión y sus permisos quedan suspendidos. Esta acción queda registrada en bitácora.`,
        });
    });
}

if (btnNuevo) btnNuevo.addEventListener("click", () => abrirPanel({ modo: "new" }));

// ---------------------------------------------------------------------------
// Modales de acciones (info + motivo)
// ---------------------------------------------------------------------------
function abrirInfoModal({ kind, title, text }) {
    state.pendingAction = { kind, requireMotivo: false };
    infoTitle.textContent = title;
    infoText.innerHTML = text;
    infoModal.showModal();
}

function abrirMotivoModal({ kind, title, text }) {
    state.pendingAction = { kind, requireMotivo: true };
    motivoTitle.textContent = title;
    motivoText.innerHTML = text;
    motivoInput.value = "";
    motivoError.hidden = true;
    motivoModal.showModal();
}

infoModal.addEventListener("close", () => {
    if (infoModal.returnValue !== "confirm") { state.pendingAction = null; return; }
    ejecutarAccion(state.pendingAction.kind);
    state.pendingAction = null;
});

motivoBtn.addEventListener("click", (e) => {
    const motivo = motivoInput.value.trim();
    if (!motivo) {
        e.preventDefault();
        motivoError.textContent = "El motivo es obligatorio.";
        motivoError.hidden = false;
    }
});

motivoModal.addEventListener("close", () => {
    if (motivoModal.returnValue !== "confirm") { state.pendingAction = null; return; }
    const motivo = motivoInput.value.trim();
    if (!motivo) { state.pendingAction = null; return; }
    ejecutarAccion(state.pendingAction.kind, { motivo });
    state.pendingAction = null;
});

async function ejecutarAccion(kind, body = {}) {
    if (!state.panelPk) return;
    const id = state.panelPk;
    const base = `${API_URL}${id}/`;
    try {
        if (kind === "reenviar") {
            await apiPost(`${base}reenviar-link-activacion/`, {});
        } else if (kind === "cancelar_invitacion") {
            await apiPost(`${base}cancelar-invitacion/`, body);
        } else if (kind === "inactivar") {
            await apiPost(`${base}inactivar/`, body);
        } else if (kind === "reactivar") {
            await apiPost(`${base}reactivar/`, {});
        } else if (kind === "resetear_2fa") {
            await apiPost(`${base}resetear-2fa/`, body);
        } else if (kind === "reset_password") {
            await apiPost(`${base}restablecer-pwd/`, {});
        }
        // Recarga el usuario y refresca state card + grid
        const actualizado = await apiGet(base);
        renderEstadoCard(false, actualizado);
        render2FaSection(false, actualizado);
        state.usuario = actualizado;
        await cargarDatos();
    } catch (e) {
        const msg = e.body && e.body.detail ? e.body.detail :
            (e.body && e.body.motivo ? e.body.motivo.join(" ") :
            (e.message || "Error al ejecutar la acción."));
        alert(msg);
    }
}

// ---------------------------------------------------------------------------
// Inicialización del grid
// ---------------------------------------------------------------------------
async function initGrid() {
    await customElements.whenDefined("smart-grid");
    gridRef = document.getElementById("usr-grid");
    puedeModRef = gridRef.dataset.puedeMod === "1";
    puedeDelRef = gridRef.dataset.puedeDel === "1";

    await new Promise((resolve) => requestAnimationFrame(resolve));

    gridRef.appearance = {
        alternationCount: 0, showRowHeader: false, showColumnLines: false,
        showRowLines: true, showToolbar: false, allowHover: true,
        autoShowColumnFilterButton: false,
    };
    gridRef.selection = { enabled: true, mode: "one" };
    gridRef.sorting = { enabled: true, mode: "one" };
    gridRef.filtering = { enabled: true, filterRow: { visible: false }, filterMenu: { visible: true } };
    gridRef.editing = { enabled: false };
    gridRef.behavior = { columnResizeMode: "growAndShrink" };
    gridRef.paging = { enabled: false };
    gridRef.pager = { visible: false };

    gridRef.columns = [
        {
            label: "Nombre", dataField: "nombre_completo", width: "30%", allowEdit: false,
            formatFunction: (s) => {
                const r = s.row && s.row.data ? s.row.data : {};
                const ini = iniciales(r.first_name, r.last_name, r.username);
                const safeFoto = safeImageUrl(r.foto);
                const hue = hueFromString(r.username || r.email || "");
                const avatarAttrs = safeFoto ? "" : ` data-hue="${hue}"`;
                const avatar = safeFoto
                    ? `<img src="${safeFoto}" alt="">`
                    : escapeHtml(ini);
                const name = escapeHtml(r.nombre_completo || r.username || "—");
                const email = escapeHtml(r.email || "");
                s.template = `<span class="grid-user-cell">
                    <span class="grid-user-cell__avatar"${avatarAttrs}>${avatar}</span>
                    <span class="grid-user-cell__text">
                        <div class="grid-user-cell__name">${name}</div>
                        <div class="grid-user-cell__email">${email}</div>
                    </span>
                </span>`;
            },
        },
        {
            label: "Usuario", dataField: "username", width: "13%", allowEdit: false,
            formatFunction: (s) => {
                s.template = `<span class="mono">${escapeHtml(s.value || "")}</span>`;
            },
        },
        {
            label: "Clave empleado", dataField: "clave_empleado", width: "12%", allowEdit: false,
            formatFunction: (s) => {
                s.template = s.value
                    ? `<span class="mono">${escapeHtml(s.value)}</span>`
                    : `<span class="muted">—</span>`;
            },
        },
        {
            label: "Tipo", dataField: "tipo_usuario_clave", width: "11%", allowEdit: false,
            formatFunction: (s) => {
                const r = s.row && s.row.data ? s.row.data : {};
                if (!s.value) { s.template = `<span class="muted">—</span>`; return; }
                s.template = `<span class="${tipoBadgeClass(r.tipo_usuario_color)}">${escapeHtml(s.value)}</span>`;
            },
        },
        {
            label: "Estatus", dataField: "estado", width: "10%", allowEdit: false, allowFilter: false,
            formatFunction: (s) => {
                const label = ESTADO_LABEL[s.value] || s.value || "—";
                const cls = estadoBadgeClass(s.value);
                s.value = label;
                s.template = `<span class="${cls}">${escapeHtml(label)}</span>`;
            },
        },
        {
            label: "Última conexión", dataField: "last_login", width: "16%", allowEdit: false, allowFilter: false,
            formatFunction: (s) => {
                if (!s.value) { s.template = `<span class="muted">Nunca</span>`; return; }
                s.template = `<span class="mono">${escapeHtml(fechaHumana(s.value))}</span>`;
            },
        },
        {
            label: "Acciones", dataField: "id", width: "8%", freeze: "far",
            allowEdit: false, allowSort: false, allowFilter: false, allowExport: false,
            cellsAlign: "right",
            formatFunction: (s) => {
                const id = s.value;
                const r = s.row && s.row.data ? s.row.data : {};
                const label = escapeHtml(r.nombre_completo || r.username || "");
                // ✎ Editar siempre visible (CONS basta; DESIGN_SYSTEM §11.5).
                let html =
                    `<button type="button" class="btn-icon" data-action="edit" data-id="${id}" ` +
                    `title="Editar" aria-label="Editar ${label}">${ICON_EDIT}</button>`;
                // Inactivar: solo se renderiza si la cuenta aún puede inactivarse
                // (estado distinto de "inactive"). Si falta DEL, se muestra disabled.
                if (r.estado !== "inactive") {
                    const delDisabled = PUEDE_DEL ? "" : "disabled";
                    const delTitle = PUEDE_DEL ? "Inactivar" : "Requiere privilegio DEL";
                    html +=
                        `<button type="button" class="btn-icon btn-icon--danger" data-action="inactivar" ` +
                        `data-id="${id}" data-label="${label}" ` +
                        `title="${delTitle}" aria-label="Inactivar ${label}" ${delDisabled}>${ICON_X}</button>`;
                }
                s.template = html;
            },
        },
    ];

    gridRef.addEventListener("click", (e) => {
        const btnInact = e.target.closest('button[data-action="inactivar"]');
        if (btnInact) {
            e.stopPropagation();
            // Disparo Inactivar directo desde el grid sin abrir el slide panel.
            // ejecutarAccion lee state.panelPk, así que lo seteamos aquí.
            state.panelPk = btnInact.dataset.id;
            const label = btnInact.dataset.label || "este usuario";
            abrirMotivoModal({
                kind: "inactivar",
                title: "Inactivar cuenta",
                text: `Al inactivar a <strong>${escapeHtml(label)}</strong>, no podrá iniciar sesión y sus permisos quedan suspendidos. Esta acción queda registrada en bitácora.`,
            });
            return;
        }
        const btnEdit = e.target.closest('button[data-action="edit"]');
        if (btnEdit) {
            e.stopPropagation();
            abrirPanelEditar(btnEdit.dataset.id);
            return;
        }
    });

    await cargarDatos();
}

// ---------------------------------------------------------------------------
// Listeners de toolbar
// ---------------------------------------------------------------------------
incluirInactivosCheck.addEventListener("change", cargarDatos);
refreshBtn.addEventListener("click", cargarDatos);

// Export
if (exportBtn) {
    exportBtn.addEventListener("click", () => {
        if (!gridRef) return;
        gridRef.dataExport.fileName = exportFileName(exportBtn.dataset.programaNombre);
        try { gridRef.exportData("xlsx"); }
        catch (err) { console.error("Error al exportar:", err); alert("No se pudo exportar."); }
    });
}

// Deep-link: ?nuevo=1 o ?editar=<id>
const urlParams = new URLSearchParams(window.location.search);
if (urlParams.get("nuevo") === "1") abrirPanel({ modo: "new" });
else if (urlParams.get("editar")) abrirPanelEditar(urlParams.get("editar"));

initGrid();
