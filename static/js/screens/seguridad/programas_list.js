import { apiDelete, apiGet, apiPatch, apiPost } from "../../api.js";

const API_URL = "/api/seguridad/programas/";
const PRIV_CATALOG_URL = "/api/seguridad/privilegios/";

// SVGs inline para botones de las acciones del grid.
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
const ICON_LOCK = ICON_SVG(
    '<rect x="3" y="11" width="18" height="11" rx="2"/>' +
    '<path d="M7 11V7a5 5 0 0 1 10 0v4"/>'
);

// CONS siempre se incluye automáticamente y no se puede quitar (regla del modelo).
const REQUIRED_PRIV_CLAVES = new Set(["CONS"]);

// ---------------------------------------------------------------------------
// Refs del DOM
// ---------------------------------------------------------------------------
const incluirInactivosCheck = document.getElementById("pg-incluir-inactivos");
const refreshBtn = document.getElementById("pg-refresh");
const exportBtn = document.getElementById("pg-export");
const btnNuevo = document.getElementById("pg-btn-nuevo");
const counterValue = document.getElementById("pg-counter-value");

// Slide panel
const panel = document.getElementById("pg-panel");
const panelBackdrop = document.getElementById("pg-panel-backdrop");
const panelTitle = document.getElementById("pg-panel-title");
const panelSubtitle = document.getElementById("pg-panel-subtitle");
const panelForm = document.getElementById("pg-panel-form");
const panelClose = document.getElementById("pg-panel-close");
const panelCancel = document.getElementById("pg-panel-cancel");
const panelSubmit = document.getElementById("pg-panel-submit");
const panelDelete = document.getElementById("pg-panel-delete");
const panelGlobalError = document.getElementById("pg-panel-global-error");

// Tabs
const tabBtns = panel.querySelectorAll(".tab[data-tab]");
const tabPanelDatos = document.getElementById("pg-panel-datos");
const tabPanelPrivs = document.getElementById("pg-panel-privs");
const tabPanelSubs = document.getElementById("pg-panel-subs");
const tabBtnPrivs = document.getElementById("pg-tab-privs");
const tabBtnSubs = document.getElementById("pg-tab-subs");
const tabPrivsCount = document.getElementById("pg-tab-privs-count");
const tabSubsCount = document.getElementById("pg-tab-subs-count");

// Inputs Datos
const inputClave = document.getElementById("pg-panel-clave");
const inputUrlName = document.getElementById("pg-panel-url_name");
const inputNombre = document.getElementById("pg-panel-nombre");
const inputDescripcion = document.getElementById("pg-panel-descripcion");
const inputNombreModulo = document.getElementById("pg-panel-nombre_modulo");
const inputActivo = document.getElementById("pg-panel-activo");
const inputActivoLabel = document.getElementById("pg-panel-activo-label");
const tipoRadios = panel.querySelectorAll('input[name="tipo"]');
const tipoWarn = document.getElementById("pg-panel-tipo-warn");

// Tab PRIVS
const privsList = document.getElementById("pg-privs-list");
const privsEmpty = document.getElementById("pg-privs-empty");
const privsCountText = document.getElementById("pg-privs-count-text");
const btnAddPriv = document.getElementById("pg-btn-add-priv");
const btnAddBasePriv = document.getElementById("pg-btn-add-base-priv");

// Privilegios del usuario (ver DESIGN_SYSTEM §11).
const PUEDE_ALTA = panel.dataset.puedeAlta === "1";
const PUEDE_MOD = panel.dataset.puedeMod === "1";
const PUEDE_DEL = panel.dataset.puedeDel === "1";

// Tab SUBS
const subsList = document.getElementById("pg-subs-list");
const subsEmpty = document.getElementById("pg-subs-empty");
const subsCountText = document.getElementById("pg-subs-count-text");
const btnAddSub = document.getElementById("pg-btn-add-sub");

// Modal Agregar privilegio
const addPrivModal = document.getElementById("pg-add-priv-modal");
const addPrivList = document.getElementById("pg-add-priv-list");
const addPrivEmpty = document.getElementById("pg-add-priv-empty");
const addPrivSearch = document.getElementById("pg-add-priv-search");
const addPrivConfirm = document.getElementById("pg-add-priv-confirm");
const addPrivCancel = document.getElementById("pg-add-priv-cancel");
const addPrivClose = document.getElementById("pg-add-priv-close");
const addPrivCount = document.getElementById("pg-add-priv-count");
const addPrivError = document.getElementById("pg-add-priv-error");

// Modal Asignar subprograma
const addSubModal = document.getElementById("pg-add-sub-modal");
const addSubTitle = document.getElementById("pg-add-sub-title");
const addSubList = document.getElementById("pg-add-sub-list");
const addSubEmpty = document.getElementById("pg-add-sub-empty");
const addSubSearch = document.getElementById("pg-add-sub-search");
const addSubConfirm = document.getElementById("pg-add-sub-confirm");
const addSubCancel = document.getElementById("pg-add-sub-cancel");
const addSubClose = document.getElementById("pg-add-sub-close");
const addSubError = document.getElementById("pg-add-sub-error");

// Modal confirmar eliminación
const confirmDeleteDialog = document.getElementById("pg-confirm-delete");
const confirmDeleteText = document.getElementById("pg-confirm-text");

// Modal "Privilegio en uso" (bloqueo informativo, no se puede quitar)
const privInUseModal = document.getElementById("pg-priv-inuse-modal");
const privInUseText = document.getElementById("pg-priv-inuse-text");
const privInUseSample = document.getElementById("pg-priv-inuse-sample");

// ---------------------------------------------------------------------------
// Estado global
// ---------------------------------------------------------------------------
const state = {
    panelPk: null,
    panelActivoTab: "datos",
    // Privilegios asignados al programa en edición. Map<id, {id, clave, nombre, base}>
    privilegiosAsignados: new Map(),
    // Subprogramas asignados. Map<id, {id, clave, nombre, tipo, tipo_display}>
    subprogramasAsignados: new Map(),
    // Catálogo global de privilegios (cargado una vez). Lista [{id, clave, nombre, base}]
    catalogoPrivilegios: [],
    // Cache de programas huérfanos (sub/función sin padre) para el modal SUBS.
    cacheHuerfanos: null,
    // Selección actual en modal Agregar privilegio: Set<id>
    addPrivSelection: new Set(),
    // Selección actual en modal Asignar subprograma: id | null
    addSubSelection: null,
    // Para el delete confirmation
    pendingDeleteId: null,
    pendingDeleteClave: null,
    pendingDeleteNombre: null,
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
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function slugify(text) {
    if (!text) return "datos";
    return text
        .normalize("NFD").replace(/[̀-ͯ]/g, "")
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "_")
        .replace(/^_+|_+$/g, "");
}

function exportFileName(programaNombre) {
    const slug = slugify(programaNombre);
    const fecha = new Date().toISOString().slice(0, 10);
    return `OOS_${slug}_${fecha}`;
}

function actualizarContador(n) {
    counterValue.textContent = new Intl.NumberFormat("es-MX").format(n);
}

function tipoLabel(tipo) {
    return { 0: "Programa", 1: "Subprograma", 2: "Función" }[Number(tipo)] || "—";
}

function tipoPill(tipo) {
    const t = Number(tipo);
    const cls = t === 0 ? "pill--active" : (t === 1 ? "pill--pending" : "pill--inactive");
    return `<span class="pill ${cls}">${tipoLabel(t)}</span>`;
}

function getTipoSeleccionado() {
    for (const r of tipoRadios) if (r.checked) return Number(r.value);
    return 0;
}

function setTipoSeleccionado(tipo) {
    for (const r of tipoRadios) r.checked = Number(r.value) === Number(tipo);
}

// ---------------------------------------------------------------------------
// Carga de datos del grid
// ---------------------------------------------------------------------------

async function cargarDatos() {
    if (!gridRef) return;
    try {
        const params = new URLSearchParams();
        params.set("page_size", "10000");
        if (!incluirInactivosCheck.checked) params.set("activo", "true");
        const data = await apiGet(`${API_URL}?${params.toString()}`);
        const items = data.results || [];
        actualizarContador(data.count || items.length);
        gridRef.dataSource = new window.Smart.DataAdapter({
            dataSource: items,
            dataFields: [
                { name: "id", dataType: "number" },
                { name: "clave", dataType: "string" },
                { name: "nombre", dataType: "string" },
                { name: "tipo", dataType: "number" },
                { name: "tipo_display", dataType: "string" },
                { name: "nombre_modulo", dataType: "string" },
                { name: "url_name", dataType: "string" },
                { name: "privilegios_count", dataType: "number" },
                { name: "subprogramas_count", dataType: "number" },
                { name: "activo", dataType: "boolean" },
            ],
        });
    } catch (e) {
        console.error("Error cargando programas:", e);
        actualizarContador(0);
    }
}

// ---------------------------------------------------------------------------
// Cargas auxiliares (catálogo de privilegios + huérfanos para subprogramas)
// ---------------------------------------------------------------------------

async function cargarCatalogoPrivilegios() {
    if (state.catalogoPrivilegios.length > 0) return state.catalogoPrivilegios;
    try {
        const data = await apiGet(`${PRIV_CATALOG_URL}?page_size=1000&activo=true&ordering=orden,clave`);
        state.catalogoPrivilegios = (data.results || []).map(p => ({
            id: p.id,
            clave: p.clave,
            nombre: p.nombre,
            base: Boolean(p.base),
        }));
    } catch (e) {
        console.error("Error cargando catálogo de privilegios:", e);
        state.catalogoPrivilegios = [];
    }
    return state.catalogoPrivilegios;
}

async function cargarHuerfanos() {
    // Programas sin padre que sean SUBPROGRAMA (1) o FUNCION (2) y activos.
    // Filtrado en backend por tipo NO es múltiple, así que pedimos todos los activos
    // y filtramos en el cliente por tipo != 0 y subprogramas_count === 0.
    try {
        const data = await apiGet(`${API_URL}?page_size=10000&activo=true&ordering=clave`);
        const items = data.results || [];
        // Un huérfano es un sub/función sin padre. No tenemos campo padre en el
        // serializer, pero sí sabemos: candidatos = tipo!=PROGRAMA. Para verificar
        // que no tienen padre, traemos la lista completa y armamos el set de hijos
        // mirando subprogramas_asignados de todos los programas (que SÍ vienen en
        // cada item solo si pedimos detalle). Como el list serializer ya incluye
        // subprogramas_asignados, agregamos cada hijo a un set y excluímos.
        const conPadre = new Set();
        for (const p of items) {
            if (Array.isArray(p.subprogramas_asignados)) {
                for (const h of p.subprogramas_asignados) conPadre.add(h.id);
            }
        }
        return items.filter(p =>
            Number(p.tipo) !== 0 && !conPadre.has(p.id)
        );
    } catch (e) {
        console.error("Error cargando huérfanos:", e);
        return [];
    }
}

// ---------------------------------------------------------------------------
// Render de tabs PRIVS y SUBS
// ---------------------------------------------------------------------------

function renderPrivs() {
    const count = state.privilegiosAsignados.size;
    if (tabPrivsCount) {
        tabPrivsCount.textContent = String(count);
        tabPrivsCount.hidden = count === 0;
    }
    privsCountText.textContent = `${count} privilegio${count === 1 ? "" : "s"} asignado${count === 1 ? "" : "s"}`;

    // Limpiar lista (mantener el placeholder de vacío)
    privsList.querySelectorAll(".chip-item").forEach(el => el.remove());
    privsEmpty.hidden = count > 0;

    if (count === 0) return;

    // Ordenar: CONS primero, luego por clave
    const items = Array.from(state.privilegiosAsignados.values()).sort((a, b) => {
        const aReq = REQUIRED_PRIV_CLAVES.has(a.clave) ? 0 : 1;
        const bReq = REQUIRED_PRIV_CLAVES.has(b.clave) ? 0 : 1;
        if (aReq !== bReq) return aReq - bReq;
        return a.clave.localeCompare(b.clave);
    });
    for (const p of items) {
        const required = REQUIRED_PRIV_CLAVES.has(p.clave);
        const el = document.createElement("div");
        el.className = `chip-item ${required ? "chip-item--required" : ""}`;
        el.dataset.id = String(p.id);
        el.innerHTML = `
            <span class="chip-item__key mono">${escapeHtml(p.clave)}</span>
            <div class="chip-item__body">
                <div class="chip-item__title">${escapeHtml(p.nombre)}</div>
            </div>
            ${required
                ? `<span class="chip-item__lock" title="Obligatorio">${ICON_LOCK}</span>`
                : `<button type="button" class="btn-icon" data-action="remove-priv" data-id="${p.id}" ` +
                  `title="${PUEDE_MOD ? "Quitar" : "Requiere privilegio MOD"}" ` +
                  `aria-label="Quitar ${escapeHtml(p.clave)}" ${PUEDE_MOD ? "" : "disabled"}>${ICON_TRASH}</button>`
            }
        `;
        privsList.appendChild(el);
    }
}

function renderSubs() {
    const count = state.subprogramasAsignados.size;
    if (tabSubsCount) {
        tabSubsCount.textContent = String(count);
        tabSubsCount.hidden = count === 0;
    }
    subsCountText.textContent = count === 0
        ? "Este programa aún no tiene subprogramas."
        : `${count} subprograma${count === 1 ? "" : "s"} asignado${count === 1 ? "" : "s"}.`;

    subsList.querySelectorAll(".row-item").forEach(el => el.remove());
    subsEmpty.hidden = count > 0;

    if (count === 0) return;

    const items = Array.from(state.subprogramasAsignados.values())
        .sort((a, b) => a.clave.localeCompare(b.clave));
    for (const s of items) {
        const el = document.createElement("div");
        el.className = "row-item";
        el.dataset.id = String(s.id);
        el.innerHTML = `
            <div class="row-item__body">
                <div class="row-item__title">${escapeHtml(s.nombre)}</div>
                <div class="row-item__sub mono">${escapeHtml(s.clave)}</div>
            </div>
            <span class="pill ${Number(s.tipo) === 1 ? "pill--pending" : "pill--inactive"}">${escapeHtml(s.tipo_display || tipoLabel(s.tipo))}</span>
            <button type="button" class="btn-icon" data-action="remove-sub" data-id="${s.id}"
                title="${PUEDE_MOD ? "Quitar como subprograma" : "Requiere privilegio MOD"}"
                aria-label="Quitar ${escapeHtml(s.clave)}" ${PUEDE_MOD ? "" : "disabled"}>${ICON_TRASH}</button>
        `;
        subsList.appendChild(el);
    }
}

// ---------------------------------------------------------------------------
// Visibilidad de tabs según tipo
// ---------------------------------------------------------------------------

function actualizarVisibilidadTabs() {
    const tipo = getTipoSeleccionado();
    const esNuevo = !state.panelPk;
    const mostrarPrivs = tipo !== 2; // No FUNCION
    const mostrarSubs = tipo === 0 && !esNuevo; // Solo PROGRAMA editando

    tabBtnPrivs.hidden = !mostrarPrivs;
    tabBtnSubs.hidden = !mostrarSubs;

    // Si la tab activa se ocultó, regresar a Datos
    if (state.panelActivoTab === "privs" && !mostrarPrivs) cambiarTab("datos");
    if (state.panelActivoTab === "subs" && !mostrarSubs) cambiarTab("datos");

    // Warning de qué relaciones se perderán al guardar con el tipo seleccionado.
    // Solo aplica en edición (las altas nuevas no tienen relaciones previas).
    if (state.panelPk) {
        const perderPrivs = tipo === 2 ? state.privilegiosAsignados.size : 0;
        const perderSubs = tipo !== 0 ? state.subprogramasAsignados.size : 0;
        if (perderPrivs > 0 || perderSubs > 0) {
            const tipoNombre = tipo === 1 ? "Subprograma" : "Función";
            const partes = [];
            if (perderPrivs > 0) {
                partes.push(
                    `<b>${perderPrivs} privilegio${perderPrivs === 1 ? "" : "s"}</b>`
                );
            }
            if (perderSubs > 0) {
                partes.push(
                    `<b>${perderSubs} subprograma${perderSubs === 1 ? "" : "s"}</b> hijo${perderSubs === 1 ? "" : "s"}`
                );
            }
            tipoWarn.innerHTML =
                `⚠ Al guardar como ${tipoNombre} se quitarán ${partes.join(" y ")}.`;
            tipoWarn.hidden = false;
        } else {
            tipoWarn.hidden = true;
            tipoWarn.textContent = "";
        }
    } else {
        tipoWarn.hidden = true;
        tipoWarn.textContent = "";
    }
}

function cambiarTab(nombre) {
    state.panelActivoTab = nombre;
    for (const btn of tabBtns) {
        const activo = btn.dataset.tab === nombre;
        btn.classList.toggle("tab--active", activo);
        btn.setAttribute("aria-selected", activo ? "true" : "false");
    }
    tabPanelDatos.hidden = nombre !== "datos";
    tabPanelPrivs.hidden = nombre !== "privs";
    tabPanelSubs.hidden = nombre !== "subs";
    if (nombre === "datos") tabPanelDatos.classList.add("tab-panel--active"); else tabPanelDatos.classList.remove("tab-panel--active");
    if (nombre === "privs") tabPanelPrivs.classList.add("tab-panel--active"); else tabPanelPrivs.classList.remove("tab-panel--active");
    if (nombre === "subs") tabPanelSubs.classList.add("tab-panel--active"); else tabPanelSubs.classList.remove("tab-panel--active");
}

for (const btn of tabBtns) {
    btn.addEventListener("click", () => cambiarTab(btn.dataset.tab));
}

// ---------------------------------------------------------------------------
// Errores en el panel
// ---------------------------------------------------------------------------

function panelSetFieldError(field, message) {
    const errorEl = document.getElementById(`pg-panel-${field}-error`);
    const inputEl = document.getElementById(`pg-panel-${field}`);
    if (!errorEl) return;
    const row = inputEl ? inputEl.closest(".form-row") : null;
    if (message) {
        errorEl.textContent = message;
        errorEl.hidden = false;
        if (row) row.classList.add("has-error");
    } else {
        errorEl.hidden = true;
        errorEl.textContent = "";
        if (row) row.classList.remove("has-error");
    }
}

function panelLimpiarErrores() {
    ["clave", "nombre", "descripcion", "nombre_modulo", "url_name", "tipo"].forEach(f => panelSetFieldError(f, ""));
    panelGlobalError.hidden = true;
    panelGlobalError.textContent = "";
}

function panelMostrarErrorGlobal(message) {
    panelGlobalError.textContent = message;
    panelGlobalError.hidden = false;
}

function panelAplicarErroresDRF(errors) {
    if (typeof errors !== "object" || errors === null) {
        panelMostrarErrorGlobal("Error al guardar.");
        return;
    }
    if (errors.detail) { panelMostrarErrorGlobal(errors.detail); return; }
    if (errors.non_field_errors) panelMostrarErrorGlobal(errors.non_field_errors.join(" "));

    const fields = ["clave", "nombre", "descripcion", "nombre_modulo", "url_name", "tipo"];
    for (const f of fields) {
        if (errors[f]) {
            panelSetFieldError(f, Array.isArray(errors[f]) ? errors[f].join(" ") : String(errors[f]));
        }
    }
    if (errors.privilegio_ids) {
        panelMostrarErrorGlobal(
            "Privilegios: " + (Array.isArray(errors.privilegio_ids)
                ? errors.privilegio_ids.join(" ")
                : String(errors.privilegio_ids))
        );
    }
    if (errors.subprograma_ids) {
        panelMostrarErrorGlobal(
            "Subprogramas: " + (Array.isArray(errors.subprograma_ids)
                ? errors.subprograma_ids.join(" ")
                : String(errors.subprograma_ids))
        );
    }
}

// ---------------------------------------------------------------------------
// Apertura / cierre del panel
// ---------------------------------------------------------------------------

function resetPanel() {
    panelLimpiarErrores();
    inputClave.value = "";
    inputUrlName.value = "";
    inputNombre.value = "";
    inputDescripcion.value = "";
    inputNombreModulo.value = "";
    inputActivo.checked = true;
    inputActivoLabel.textContent = "Activo";
    setTipoSeleccionado(0);
    state.privilegiosAsignados.clear();
    state.subprogramasAsignados.clear();
    renderPrivs();
    renderSubs();
    cambiarTab("datos");
}

function abrirPanel({ modo, registro = null, cargando = false }) {
    resetPanel();
    state.panelPk = registro ? registro.id : null;
    panelForm.dataset.pk = state.panelPk || "";

    const programaNombre = panel.dataset.programaNombre || "registro";

    if (modo === "edit") {
        panelTitle.textContent = `Edición - ${programaNombre}`;
        if (cargando || !registro) {
            panelSubtitle.textContent = "Cargando…";
            panel.setAttribute("data-loading", "true");
            if (panelDelete) panelDelete.hidden = true;
        } else {
            panelSubtitle.textContent = registro.clave
                ? `${registro.clave} · ${tipoLabel(registro.tipo)} · ${registro.nombre_modulo || "—"}`
                : registro.nombre || "";
            inputClave.value = registro.clave || "";
            inputUrlName.value = registro.url_name || "";
            inputNombre.value = registro.nombre || "";
            inputDescripcion.value = registro.descripcion || "";
            inputNombreModulo.value = registro.nombre_modulo || "";
            inputActivo.checked = Boolean(registro.activo);
            inputActivoLabel.textContent = registro.activo ? "Activo" : "Inactivo";
            setTipoSeleccionado(registro.tipo ?? 0);

            // Cargar relaciones
            if (Array.isArray(registro.privilegios_asignados)) {
                for (const p of registro.privilegios_asignados) {
                    state.privilegiosAsignados.set(p.id, {
                        id: p.id, clave: p.clave, nombre: p.nombre, base: Boolean(p.base),
                    });
                }
            }
            if (Array.isArray(registro.subprogramas_asignados)) {
                for (const s of registro.subprogramas_asignados) {
                    state.subprogramasAsignados.set(s.id, {
                        id: s.id, clave: s.clave, nombre: s.nombre,
                        tipo: s.tipo, tipo_display: s.tipo_display,
                    });
                }
            }
            renderPrivs();
            renderSubs();

            panel.removeAttribute("data-loading");
            if (panelDelete) {
                panelDelete.hidden = false;
                panelDelete.dataset.id = registro.id;
                panelDelete.dataset.clave = registro.clave || "";
                panelDelete.dataset.nombre = registro.nombre || "";
            }
        }
    } else {
        panelTitle.textContent = `Nuevo - ${programaNombre}`;
        panelSubtitle.textContent = "Crea un programa, subprograma o función ejecutable del sistema.";
        panel.removeAttribute("data-loading");
        if (panelDelete) panelDelete.hidden = true;
    }
    panelSubmit.textContent = "Guardar";
    actualizarVisibilidadTabs();
    aplicarEstadoPanel(modo);

    if (panel.getAttribute("data-open") === "true") {
        if (!cargando) inputClave.focus();
        return;
    }
    panel.hidden = false;
    panelBackdrop.hidden = false;
    requestAnimationFrame(() => {
        panel.setAttribute("data-open", "true");
        panelBackdrop.setAttribute("data-open", "true");
        if (!cargando) inputClave.focus();
    });
}

// Aplica estados deshabilitado/readonly según privilegios y modo (DESIGN_SYSTEM §11).
// Cubre inputs, radios, checkbox, botones de tabs internos, y luego los
// botones dinámicos de chips/subprogramas también se renderizan con disabled
// en sus respectivas funciones render.
function aplicarEstadoPanel(modo) {
    const editable = modo === "new" ? PUEDE_ALTA : PUEDE_MOD;
    const claveRequerida = modo === "new" ? "ALTA" : "MOD";
    const tooltip = editable ? "" : `Requiere privilegio ${claveRequerida}`;

    panelForm.querySelectorAll("input, textarea, select").forEach((el) => {
        if (el.type === "checkbox" || el.type === "radio" || el.tagName === "SELECT") {
            el.disabled = !editable;
        } else if (el.type !== "hidden") {
            el.readOnly = !editable;
        }
    });

    // Botones de tabs internos (Agregar base, Agregar privilegio, Agregar subprograma).
    if (btnAddPriv) {
        btnAddPriv.disabled = !editable;
        btnAddPriv.title = editable ? "Agregar privilegio" : tooltip;
    }
    if (btnAddBasePriv) {
        btnAddBasePriv.disabled = !editable;
        btnAddBasePriv.title = editable ? "Agregar los privilegios marcados como base del catálogo" : tooltip;
    }
    if (btnAddSub) {
        btnAddSub.disabled = !editable;
        btnAddSub.title = editable ? "Agregar subprograma" : tooltip;
    }

    panelSubmit.disabled = !editable;
    panelSubmit.title = tooltip;
}

function cerrarPanel() {
    panel.removeAttribute("data-open");
    panelBackdrop.removeAttribute("data-open");
    setTimeout(() => {
        panel.hidden = true;
        panelBackdrop.hidden = true;
    }, 250);
    state.panelPk = null;
    state.cacheHuerfanos = null;
}

async function abrirPanelEditar(id) {
    abrirPanel({ modo: "edit", cargando: true });
    try {
        const registro = await apiGet(`${API_URL}${id}/`);
        abrirPanel({ modo: "edit", registro });
    } catch (e) {
        cerrarPanel();
        alert(`No se pudo cargar el registro: ${e.message}`);
    }
}

// ---------------------------------------------------------------------------
// Eventos: normalización en vivo + cambio de tipo + estatus toggle
// ---------------------------------------------------------------------------

inputClave.addEventListener("input", () => {
    inputClave.value = inputClave.value.toUpperCase().replace(/[^A-Z0-9_]/g, "");
    if (inputClave.value.length >= 3) panelSetFieldError("clave", "");
});
inputUrlName.addEventListener("input", () => {
    inputUrlName.value = inputUrlName.value.toLowerCase().replace(/[^a-z0-9_]/g, "");
    if (inputUrlName.value) panelSetFieldError("url_name", "");
});
inputNombre.addEventListener("input", () => {
    if (inputNombre.value.trim()) panelSetFieldError("nombre", "");
});
inputNombreModulo.addEventListener("input", () => {
    if (inputNombreModulo.value.trim()) panelSetFieldError("nombre_modulo", "");
});
inputActivo.addEventListener("change", () => {
    inputActivoLabel.textContent = inputActivo.checked ? "Activo" : "Inactivo";
});

for (const r of tipoRadios) {
    r.addEventListener("change", () => {
        // NO vaciamos state al cambiar de tipo: el usuario puede regresar el tipo
        // y queremos preservar privilegios y subprogramas hasta que confirme con
        // Guardar. El warning de actualizarVisibilidadTabs() avisa qué se perdería
        // si guardase con el tipo actual.
        actualizarVisibilidadTabs();
    });
}

// ---------------------------------------------------------------------------
// Modal: Agregar privilegio
// ---------------------------------------------------------------------------

function actualizarBotonAddPriv() {
    const n = state.addPrivSelection.size;
    addPrivConfirm.disabled = n === 0;
    if (n > 0) {
        addPrivCount.textContent = `(${n})`;
        addPrivCount.hidden = false;
    } else {
        addPrivCount.hidden = true;
    }
}

function renderListaAgregarPrivilegio() {
    addPrivList.querySelectorAll(".row-pick").forEach(el => el.remove());
    const q = (addPrivSearch.value || "").trim().toLowerCase();
    const asignados = state.privilegiosAsignados;
    const disponibles = state.catalogoPrivilegios.filter(p =>
        !asignados.has(p.id) &&
        (!q || p.clave.toLowerCase().includes(q) || p.nombre.toLowerCase().includes(q))
    );
    addPrivEmpty.hidden = disponibles.length > 0;
    if (disponibles.length === 0) return;
    for (const p of disponibles) {
        const checked = state.addPrivSelection.has(p.id);
        const el = document.createElement("label");
        el.className = `row-pick ${checked ? "row-pick--active" : ""}`;
        el.dataset.id = String(p.id);
        el.innerHTML = `
            <input type="checkbox" data-id="${p.id}" ${checked ? "checked" : ""}>
            <span class="row-pick__key mono">${escapeHtml(p.clave)}</span>
            <div class="row-pick__body">
                <div class="row-pick__title">${escapeHtml(p.nombre)}</div>
            </div>
        `;
        addPrivList.appendChild(el);
    }
}

async function abrirModalAgregarPrivilegio() {
    addPrivError.hidden = true;
    addPrivSearch.value = "";
    state.addPrivSelection = new Set();
    actualizarBotonAddPriv();
    await cargarCatalogoPrivilegios();
    renderListaAgregarPrivilegio();
    if (typeof addPrivModal.showModal === "function") addPrivModal.showModal();
    else addPrivModal.setAttribute("open", "open");
    requestAnimationFrame(() => addPrivSearch.focus());
}

function cerrarModalAgregarPrivilegio() {
    if (typeof addPrivModal.close === "function") addPrivModal.close();
    else addPrivModal.removeAttribute("open");
}

addPrivSearch.addEventListener("input", renderListaAgregarPrivilegio);
addPrivList.addEventListener("change", e => {
    const cb = e.target.closest('input[type="checkbox"]');
    if (!cb) return;
    const id = Number(cb.dataset.id);
    if (cb.checked) state.addPrivSelection.add(id);
    else state.addPrivSelection.delete(id);
    const row = cb.closest(".row-pick");
    if (row) row.classList.toggle("row-pick--active", cb.checked);
    actualizarBotonAddPriv();
});
addPrivConfirm.addEventListener("click", () => {
    for (const id of state.addPrivSelection) {
        const p = state.catalogoPrivilegios.find(x => x.id === id);
        if (p) state.privilegiosAsignados.set(p.id, p);
    }
    renderPrivs();
    cerrarModalAgregarPrivilegio();
});
addPrivCancel.addEventListener("click", cerrarModalAgregarPrivilegio);
addPrivClose.addEventListener("click", cerrarModalAgregarPrivilegio);

// Modal "Privilegio en uso" — bloqueo informativo cuando no se puede quitar
function abrirModalPrivilegioEnUso(privClave, privNombre, count, sample) {
    privInUseText.textContent = (
        `"${privClave} — ${privNombre}" está asignado a ${count} ` +
        `${count === 1 ? "usuario" : "usuarios"} en alguna responsabilidad. ` +
        "Mientras esté en uso, no se puede quitar de este programa."
    );
    // Render del sample de quién lo usa (máximo 5)
    privInUseSample.innerHTML = "";
    if (Array.isArray(sample) && sample.length > 0) {
        for (const item of sample) {
            const row = document.createElement("div");
            row.className = "row-pick";
            row.style.cursor = "default";
            row.innerHTML = `
                <div class="row-pick__body">
                    <div class="row-pick__title">${escapeHtml(item.usuario || "—")}</div>
                    <div class="row-pick__sub">${escapeHtml(item.responsabilidad || "—")}</div>
                </div>
            `;
            privInUseSample.appendChild(row);
        }
        if (count > sample.length) {
            const more = document.createElement("div");
            more.className = "empty-state empty-state--inline";
            more.textContent = `…y ${count - sample.length} más.`;
            privInUseSample.appendChild(more);
        }
        privInUseSample.hidden = false;
    } else {
        privInUseSample.hidden = true;
    }
    if (typeof privInUseModal.showModal === "function") privInUseModal.showModal();
    else privInUseModal.setAttribute("open", "open");
}

// Quitar privilegio asignado (chip): si el programa ya existe, consulta primero
// cuántas asignaciones tiene; si hay 1+, bloquea con modal informativo.
privsList.addEventListener("click", async e => {
    const btn = e.target.closest('button[data-action="remove-priv"]');
    if (!btn) return;
    const id = Number(btn.dataset.id);
    const priv = state.privilegiosAsignados.get(id);
    if (!priv) return;

    // Alta nueva del programa: aún no hay BD, quitar libremente del Set local.
    if (!state.panelPk) {
        state.privilegiosAsignados.delete(id);
        renderPrivs();
        return;
    }

    // Edición: verificar uso antes de quitar.
    btn.disabled = true;
    try {
        const data = await apiGet(
            `${API_URL}${state.panelPk}/priv-usages/?privilegio_id=${id}`
        );
        const count = Number(data.count || 0);
        if (count > 0) {
            abrirModalPrivilegioEnUso(priv.clave, priv.nombre, count, data.sample || []);
        } else {
            state.privilegiosAsignados.delete(id);
            renderPrivs();
        }
    } catch (err) {
        const msg = (err.body && err.body.detail) ? err.body.detail : err.message;
        alert(`No se pudo verificar el uso del privilegio: ${msg}`);
    } finally {
        btn.disabled = false;
    }
});

btnAddPriv.addEventListener("click", abrirModalAgregarPrivilegio);

// "Agregar base": agrega de un click todos los privilegios del catálogo
// marcados como base que no estén ya asignados al programa.
async function agregarPrivilegiosBase() {
    btnAddBasePriv.disabled = true;
    try {
        await cargarCatalogoPrivilegios();
        let agregados = 0;
        for (const p of state.catalogoPrivilegios) {
            if (p.base && !state.privilegiosAsignados.has(p.id)) {
                state.privilegiosAsignados.set(p.id, p);
                agregados++;
            }
        }
        if (agregados > 0) renderPrivs();
    } catch (e) {
        console.error("Error agregando privilegios base:", e);
    } finally {
        btnAddBasePriv.disabled = false;
    }
}
btnAddBasePriv.addEventListener("click", agregarPrivilegiosBase);

// ---------------------------------------------------------------------------
// Modal: Asignar subprograma
// ---------------------------------------------------------------------------

function renderListaAsignarSubprograma(huerfanos) {
    addSubList.querySelectorAll(".row-pick").forEach(el => el.remove());
    const q = (addSubSearch.value || "").trim().toLowerCase();
    const asignados = state.subprogramasAsignados;
    const propio = state.panelPk;
    const disponibles = huerfanos.filter(p =>
        !asignados.has(p.id) &&
        p.id !== propio &&
        (!q || p.clave.toLowerCase().includes(q) || (p.nombre || "").toLowerCase().includes(q))
    );
    addSubEmpty.hidden = disponibles.length > 0;
    if (disponibles.length === 0) return;
    for (const p of disponibles) {
        const checked = state.addSubSelection === p.id;
        const el = document.createElement("label");
        el.className = `row-pick ${checked ? "row-pick--active" : ""}`;
        el.dataset.id = String(p.id);
        el.innerHTML = `
            <input type="radio" name="pg-add-sub-radio" data-id="${p.id}" ${checked ? "checked" : ""}>
            <div class="row-pick__body">
                <div class="row-pick__title">${escapeHtml(p.nombre)}</div>
                <div class="row-pick__sub mono">${escapeHtml(p.clave)}</div>
            </div>
            <span class="pill ${Number(p.tipo) === 1 ? "pill--pending" : "pill--inactive"}">${escapeHtml(p.tipo_display || tipoLabel(p.tipo))}</span>
        `;
        addSubList.appendChild(el);
    }
}

async function abrirModalAsignarSubprograma() {
    addSubError.hidden = true;
    addSubSearch.value = "";
    state.addSubSelection = null;
    addSubConfirm.disabled = true;
    addSubTitle.textContent = `Agregar subprograma a "${inputNombre.value || "este programa"}"`;
    const huerfanos = state.cacheHuerfanos || await cargarHuerfanos();
    state.cacheHuerfanos = huerfanos;
    renderListaAsignarSubprograma(huerfanos);
    if (typeof addSubModal.showModal === "function") addSubModal.showModal();
    else addSubModal.setAttribute("open", "open");
    requestAnimationFrame(() => addSubSearch.focus());
}

function cerrarModalAsignarSubprograma() {
    if (typeof addSubModal.close === "function") addSubModal.close();
    else addSubModal.removeAttribute("open");
}

addSubSearch.addEventListener("input", () => {
    const huerfanos = state.cacheHuerfanos || [];
    renderListaAsignarSubprograma(huerfanos);
});
addSubList.addEventListener("change", e => {
    const r = e.target.closest('input[type="radio"]');
    if (!r) return;
    state.addSubSelection = Number(r.dataset.id);
    addSubConfirm.disabled = state.addSubSelection === null;
    addSubList.querySelectorAll(".row-pick").forEach(el => {
        el.classList.toggle("row-pick--active", Number(el.dataset.id) === state.addSubSelection);
    });
});
addSubConfirm.addEventListener("click", () => {
    if (!state.addSubSelection) return;
    const huerfanos = state.cacheHuerfanos || [];
    const p = huerfanos.find(x => x.id === state.addSubSelection);
    if (p) {
        state.subprogramasAsignados.set(p.id, {
            id: p.id, clave: p.clave, nombre: p.nombre,
            tipo: p.tipo, tipo_display: p.tipo_display || tipoLabel(p.tipo),
        });
        renderSubs();
    }
    cerrarModalAsignarSubprograma();
});
addSubCancel.addEventListener("click", cerrarModalAsignarSubprograma);
addSubClose.addEventListener("click", cerrarModalAsignarSubprograma);

// Quitar subprograma asignado
subsList.addEventListener("click", e => {
    const btn = e.target.closest('button[data-action="remove-sub"]');
    if (!btn) return;
    const id = Number(btn.dataset.id);
    state.subprogramasAsignados.delete(id);
    renderSubs();
    state.cacheHuerfanos = null; // forzar refetch en próxima apertura
});

btnAddSub.addEventListener("click", abrirModalAsignarSubprograma);

// ---------------------------------------------------------------------------
// Submit del panel
// ---------------------------------------------------------------------------

panelForm.addEventListener("submit", async e => {
    e.preventDefault();
    // Guard por privilegio (DESIGN_SYSTEM §11).
    const tienePrivilegio = state.panelPk ? PUEDE_MOD : PUEDE_ALTA;
    if (!tienePrivilegio) {
        panelMostrarErrorGlobal(
            state.panelPk
                ? "No tienes privilegio MOD para guardar cambios."
                : "No tienes privilegio ALTA para crear registros."
        );
        return;
    }
    panelLimpiarErrores();

    const clave = inputClave.value.trim().toUpperCase();
    const nombre = inputNombre.value.trim();
    const nombreModulo = inputNombreModulo.value.trim();
    const urlName = inputUrlName.value.trim();
    const descripcion = inputDescripcion.value;
    const tipo = getTipoSeleccionado();
    const activo = inputActivo.checked;

    let valido = true;
    if (clave.length < 3) {
        panelSetFieldError("clave", "La clave debe tener al menos 3 caracteres.");
        valido = false;
    } else if (!/^[A-Z][A-Z0-9_]*$/.test(clave)) {
        panelSetFieldError("clave", "Solo MAYÚSCULAS, números y _. Debe empezar con letra.");
        valido = false;
    }
    if (!nombre) { panelSetFieldError("nombre", "El nombre es obligatorio."); valido = false; }
    if (!nombreModulo) { panelSetFieldError("nombre_modulo", "La aplicación es obligatoria."); valido = false; }
    if (!urlName) { panelSetFieldError("url_name", "El URL name es obligatorio."); valido = false; }
    if (!valido) { cambiarTab("datos"); return; }

    const payload = {
        clave, nombre, descripcion,
        nombre_modulo: nombreModulo, url_name: urlName,
        tipo, activo,
    };
    // Solo mandamos relaciones cuando aplican al tipo (defensivo; backend ya valida)
    if (tipo !== 2) {
        payload.privilegio_ids = Array.from(state.privilegiosAsignados.keys());
    } else {
        payload.privilegio_ids = [];
    }
    if (tipo === 0) {
        payload.subprograma_ids = Array.from(state.subprogramasAsignados.keys());
    } else {
        payload.subprograma_ids = [];
    }

    panelSubmit.disabled = true;
    const textoOriginal = panelSubmit.textContent;
    panelSubmit.textContent = "Guardando…";
    try {
        if (state.panelPk) {
            await apiPatch(`${API_URL}${state.panelPk}/`, payload);
        } else {
            await apiPost(API_URL, payload);
        }
        cerrarPanel();
        await cargarDatos();
    } catch (err) {
        if (err.body) panelAplicarErroresDRF(err.body);
        else panelMostrarErrorGlobal(err.message || "Error al guardar.");
    } finally {
        panelSubmit.disabled = false;
        panelSubmit.textContent = textoOriginal;
    }
});

// Cerrar panel: SOLO X o Cancelar (decisión patrón OOS)
panelClose.addEventListener("click", cerrarPanel);
panelCancel.addEventListener("click", cerrarPanel);

if (panelDelete) {
    panelDelete.addEventListener("click", () => {
        state.pendingDeleteId = panelDelete.dataset.id;
        state.pendingDeleteClave = panelDelete.dataset.clave || "";
        state.pendingDeleteNombre = panelDelete.dataset.nombre || "";
        const identifier = `${state.pendingDeleteClave} — ${state.pendingDeleteNombre}`;
        confirmDeleteText.textContent = `¿Confirmas la eliminación de "${identifier}"? Esta acción afecta a las responsabilidades que lo usen y queda registrada en bitácora.`;
        confirmDeleteDialog.showModal();
    });
}

if (btnNuevo) btnNuevo.addEventListener("click", () => abrirPanel({ modo: "new" }));

// Deep-link: ?nuevo=1 o ?editar=<id>
const urlParams = new URLSearchParams(window.location.search);
if (urlParams.get("nuevo") === "1") abrirPanel({ modo: "new" });
else if (urlParams.get("editar")) abrirPanelEditar(urlParams.get("editar"));

// ---------------------------------------------------------------------------
// Smart-grid: configuración + columnas
// ---------------------------------------------------------------------------

async function initGrid() {
    await customElements.whenDefined("smart-grid");
    gridRef = document.getElementById("pg-grid");
    puedeModRef = gridRef.dataset.puedeMod === "1";
    puedeDelRef = gridRef.dataset.puedeDel === "1";

    await new Promise(resolve => requestAnimationFrame(resolve));

    gridRef.appearance = {
        alternationCount: 0,
        showRowHeader: false,
        showColumnLines: false,
        showRowLines: true,
        showToolbar: false,
        allowHover: true,
        autoShowColumnFilterButton: false,
    };
    gridRef.selection = { enabled: true, mode: "one" };
    gridRef.sorting = { enabled: true, mode: "one" };
    gridRef.filtering = {
        enabled: true,
        filterRow: { visible: false },
        filterMenu: { visible: true },
    };
    gridRef.editing = { enabled: false };
    gridRef.behavior = { columnResizeMode: "growAndShrink" };
    gridRef.paging = { enabled: false };
    gridRef.pager = { visible: false };

    gridRef.columns = [
        {
            label: "Clave",
            dataField: "clave",
            width: "16%",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
            formatFunction: settings => {
                settings.template = `<span class="mono">${escapeHtml(settings.value || "")}</span>`;
            },
        },
        {
            label: "Nombre",
            dataField: "nombre",
            width: "18%",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
        },
        {
            label: "Tipo",
            dataField: "tipo",
            width: "10%",
            allowEdit: false,
            allowSort: true,
            allowFilter: false,
            formatFunction: settings => {
                const v = Number(settings.value);
                settings.value = tipoLabel(v);
                settings.template = tipoPill(v);
            },
        },
        {
            label: "Aplicación",
            dataField: "nombre_modulo",
            width: "12%",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
        },
        {
            label: "URL",
            dataField: "url_name",
            width: "13%",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
            formatFunction: settings => {
                settings.template = `<span class="mono text-muted">${escapeHtml(settings.value || "")}</span>`;
            },
        },
        {
            label: "Privs.",
            dataField: "privilegios_count",
            width: "7%",
            cellsAlign: "right",
            allowEdit: false,
            allowSort: true,
            allowFilter: false,
            formatFunction: settings => {
                const rowData = settings.row && settings.row.data ? settings.row.data : {};
                if (Number(rowData.tipo) === 2) {
                    settings.value = "—";
                    settings.template = `<span class="text-muted">—</span>`;
                } else {
                    settings.template = `<span class="mono">${Number(settings.value || 0)}</span>`;
                }
            },
        },
        {
            label: "Subprog.",
            dataField: "subprogramas_count",
            width: "8%",
            cellsAlign: "right",
            allowEdit: false,
            allowSort: true,
            allowFilter: false,
            formatFunction: settings => {
                const rowData = settings.row && settings.row.data ? settings.row.data : {};
                if (Number(rowData.tipo) !== 0) {
                    settings.value = "—";
                    settings.template = `<span class="text-muted">—</span>`;
                } else {
                    settings.template = `<span class="mono">${Number(settings.value || 0)}</span>`;
                }
            },
        },
        {
            label: "Estatus",
            dataField: "activo",
            width: "8%",
            allowEdit: false,
            allowSort: false,
            allowFilter: false,
            formatFunction: settings => {
                const v = settings.value;
                settings.value = v ? "Activo" : "Inactivo";
                settings.template = v
                    ? `<span class="pill pill--active">Activo</span>`
                    : `<span class="pill pill--inactive">Inactivo</span>`;
            },
        },
        {
            label: "Acciones",
            dataField: "id",
            width: "8%",
            freeze: "far",
            allowEdit: false,
            allowSort: false,
            allowFilter: false,
            allowExport: false,
            cellsAlign: "right",
            formatFunction: settings => {
                const id = settings.value;
                const rowData = settings.row && settings.row.data ? settings.row.data : {};
                const clave = escapeHtml(rowData.clave || "");
                const nombre = escapeHtml(rowData.nombre || "");
                // ✎ Editar siempre visible (CONS basta; DESIGN_SYSTEM §11.5).
                let html =
                    `<button type="button" class="btn-icon" data-action="edit" ` +
                    `data-id="${id}" title="Editar" aria-label="Editar ${clave}">${ICON_EDIT}</button>`;
                // 🗑 Eliminar siempre visible, disabled si falta DEL.
                const delDisabled = PUEDE_DEL ? "" : "disabled";
                const delTitle = PUEDE_DEL ? "Eliminar" : "Requiere privilegio DEL";
                html +=
                    `<button type="button" class="btn-icon btn-icon--danger" data-action="delete" ` +
                    `data-id="${id}" data-clave="${clave}" data-nombre="${nombre}" ` +
                    `title="${delTitle}" aria-label="Eliminar ${clave}" ${delDisabled}>${ICON_TRASH}</button>`;
                settings.template = html;
            },
        },
    ];

    gridRef.addEventListener("click", e => {
        const btnDel = e.target.closest('button[data-action="delete"]');
        if (btnDel) {
            e.stopPropagation();
            state.pendingDeleteId = btnDel.dataset.id;
            state.pendingDeleteClave = btnDel.dataset.clave || "";
            state.pendingDeleteNombre = btnDel.dataset.nombre || "";
            const identifier = `${state.pendingDeleteClave} — ${state.pendingDeleteNombre}`;
            confirmDeleteText.textContent = `¿Confirmas la eliminación de "${identifier}"? Esta acción afecta a las responsabilidades que lo usen y queda registrada en bitácora.`;
            confirmDeleteDialog.showModal();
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

incluirInactivosCheck.addEventListener("change", cargarDatos);
refreshBtn.addEventListener("click", cargarDatos);

confirmDeleteDialog.addEventListener("close", async () => {
    if (confirmDeleteDialog.returnValue !== "confirm" || !state.pendingDeleteId) return;
    const id = state.pendingDeleteId;
    state.pendingDeleteId = null;
    try {
        await apiDelete(`${API_URL}${id}/`);
        if (panel.getAttribute("data-open") === "true") cerrarPanel();
        await cargarDatos();
    } catch (e) {
        const msg = (e.body && e.body.detail) ? e.body.detail : e.message;
        alert(msg);
    }
});

if (exportBtn) {
    exportBtn.addEventListener("click", () => {
        if (!gridRef) return;
        gridRef.dataExport.fileName = exportFileName(exportBtn.dataset.programaNombre);
        try { gridRef.exportData("xlsx"); }
        catch (err) { console.error("Error al exportar:", err); alert("No se pudo exportar."); }
    });
}

initGrid();
