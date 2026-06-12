import { apiDelete, apiGet, apiPatch, apiPost } from "../../api.js";

// ---------------------------------------------------------------------------
// Constantes y contexto
// ---------------------------------------------------------------------------

const root = document.getElementById("mn-root");
const RESP_ID = Number(root.dataset.respId);
const RESP_NOMBRE = root.dataset.respNombre || "";
const PUEDE_MOD = root.dataset.puedeMod === "1";
const PUEDE_DEL = root.dataset.puedeDel === "1";
// Lectura de ALTA desde el panel (el split-pane raíz no lo declara).
// Ver DESIGN_SYSTEM §11.
const PUEDE_ALTA = document.getElementById("mn-panel").dataset.puedeAlta === "1";

const MENU_API = "/api/seguridad/menus/";
const MENU_PROG_API = "/api/seguridad/menu-programas/";
const PROGRAMA_API = "/api/seguridad/programas/";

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
const ICON_UP = ICON_SVG('<path d="m18 15-6-6-6 6"/>', 12);
const ICON_DOWN = ICON_SVG('<path d="m6 9 6 6 6-6"/>', 12);

// ---------------------------------------------------------------------------
// Refs del DOM
// ---------------------------------------------------------------------------

const listEl = document.getElementById("mn-list");
const listEmptyEl = document.getElementById("mn-list-empty");
const emptyEl = document.getElementById("mn-empty");
const detailEl = document.getElementById("mn-detail");
const detailIconEl = document.getElementById("mn-detail-icon");
const detailTitleEl = document.getElementById("mn-detail-title");
const detailSubEl = document.getElementById("mn-detail-sub");
const btnNuevoHeader = document.getElementById("mn-btn-nuevo");
const btnNuevoFoot = document.getElementById("mn-btn-nuevo-foot");
const btnEditarDetail = document.getElementById("mn-btn-editar-detail");
const btnAddProg = document.getElementById("mn-btn-add-prog");

// Slide panel
const panel = document.getElementById("mn-panel");
const panelBackdrop = document.getElementById("mn-panel-backdrop");
const panelTitle = document.getElementById("mn-panel-title");
const panelSubtitle = document.getElementById("mn-panel-subtitle");
const panelForm = document.getElementById("mn-panel-form");
const panelNombre = document.getElementById("mn-panel-nombre");
const panelEtiqueta = document.getElementById("mn-panel-etiqueta");
const panelOrden = document.getElementById("mn-panel-orden");
const panelIcono = document.getElementById("mn-panel-icono");
const panelIconoPicker = document.getElementById("mn-panel-icono-picker");
const panelActivo = document.getElementById("mn-panel-activo");
const panelSubmit = document.getElementById("mn-panel-submit");
const panelClose = document.getElementById("mn-panel-close");
const panelCancel = document.getElementById("mn-panel-cancel");
const panelDelete = document.getElementById("mn-panel-delete");
const panelGlobalError = document.getElementById("mn-panel-global-error");

// Modales
const confirmDeleteMenuDialog = document.getElementById("mn-confirm-delete-menu");
const confirmDeleteMenuText = document.getElementById("mn-confirm-delete-menu-text");
const confirmDeleteMenuBtn = document.getElementById("mn-confirm-delete-menu-btn");

const addProgModal = document.getElementById("mn-add-prog-modal");
const addProgList = document.getElementById("mn-add-prog-list");
const addProgSearch = document.getElementById("mn-add-prog-search");
const addProgEtiqueta = document.getElementById("mn-add-prog-etiqueta");
const addProgConfirm = document.getElementById("mn-add-prog-confirm");
const addProgError = document.getElementById("mn-add-prog-error");

const confirmRemoveProgDialog = document.getElementById("mn-confirm-remove-prog");
const confirmRemoveProgText = document.getElementById("mn-confirm-remove-prog-text");

const editProgEtiquetaDialog = document.getElementById("mn-edit-prog-etiqueta");
const editProgEtiquetaInput = document.getElementById("mn-edit-prog-etiqueta-input");
const editProgEtiquetaError = document.getElementById("mn-edit-prog-etiqueta-error");
const editProgEtiquetaConfirm = document.getElementById("mn-edit-prog-etiqueta-confirm");

// ---------------------------------------------------------------------------
// Estado
// ---------------------------------------------------------------------------

const state = {
    menus: [],
    selectedMenuId: null,
    pendingDeleteMenuId: null,
    pendingRemoveProgId: null,
    pendingRemoveProgEtiqueta: "",
    pendingEditProgId: null,
    pendingEditProgEtiquetaOriginal: "",
    panelPk: null,
    progGrid: null,
    addProgCandidates: [],
    addProgPickedId: null,
    addProgPickedNombre: "",
};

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

// Mapa nombre→SVG construido desde el icon-picker (reusa el patrón de Vista A).
const ICON_SVG_MAP = (() => {
    const map = {};
    panelIconoPicker.querySelectorAll(".icon-picker__item").forEach((btn) => {
        const name = btn.dataset.icon;
        const svg = btn.querySelector("svg");
        if (name && svg) map[name] = svg.outerHTML;
    });
    return map;
})();

function iconSvg(name, size = 14) {
    const cached = ICON_SVG_MAP[name];
    if (!cached) return "";
    // El SVG cacheado viene del picker (size 18); reusable pero el CSS controla
    // el tamaño visual a 14 vía .row-select__icon svg y .cell-icon-name__icon svg.
    return size === 18 ? cached : cached.replace(/width="18"/, `width="${size}"`).replace(/height="18"/, `height="${size}"`);
}

// ---------------------------------------------------------------------------
// Icon picker del slide panel
// ---------------------------------------------------------------------------

function setIconoSeleccionado(value) {
    panelIcono.value = value || "";
    panelIconoPicker.querySelectorAll(".icon-picker__item").forEach((btn) => {
        btn.classList.toggle("is-active", btn.dataset.icon === value);
        btn.setAttribute("aria-checked", btn.dataset.icon === value ? "true" : "false");
    });
}

panelIconoPicker.addEventListener("click", (e) => {
    const btn = e.target.closest(".icon-picker__item");
    if (!btn) return;
    const yaActivo = btn.dataset.icon === panelIcono.value;
    setIconoSeleccionado(yaActivo ? "" : btn.dataset.icon);
    panelSetFieldError("icono", "");
});

// ---------------------------------------------------------------------------
// Slide panel — alta/edición de Menu
// ---------------------------------------------------------------------------

function panelSetFieldError(field, message) {
    const errorEl = document.getElementById(`mn-panel-${field}-error`);
    const inputEl = document.getElementById(`mn-panel-${field}`);
    if (!errorEl || !inputEl) return;
    const row = inputEl.closest(".form-row");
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
    ["nombre", "etiqueta", "orden", "icono"].forEach((f) => panelSetFieldError(f, ""));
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
    if (errors.detail) {
        panelMostrarErrorGlobal(errors.detail);
        return;
    }
    if (errors.non_field_errors) {
        panelMostrarErrorGlobal(errors.non_field_errors.join(" "));
    }
    ["nombre", "etiqueta", "orden", "icono"].forEach((f) => {
        if (errors[f]) {
            panelSetFieldError(f, Array.isArray(errors[f]) ? errors[f].join(" ") : String(errors[f]));
        }
    });
}

function abrirPanel({ modo, registro = null, cargando = false }) {
    panelLimpiarErrores();
    state.panelPk = registro ? registro.id : null;
    panelForm.dataset.pk = state.panelPk || "";

    if (modo === "edit") {
        panelTitle.textContent = "Edición - Menús";
        if (cargando || !registro) {
            panelSubtitle.textContent = "Cargando…";
            panelNombre.value = "";
            panelEtiqueta.value = "";
            panelOrden.value = "";
            setIconoSeleccionado("");
            panelActivo.checked = false;
            if (panelDelete) panelDelete.hidden = true;
        } else {
            panelSubtitle.textContent = registro.etiqueta || registro.nombre || "";
            panelNombre.value = registro.nombre || "";
            panelEtiqueta.value = registro.etiqueta || "";
            panelOrden.value = registro.orden ?? "";
            setIconoSeleccionado(registro.icono || "");
            panelActivo.checked = Boolean(registro.activo);
            if (panelDelete) {
                panelDelete.hidden = false;
                panelDelete.dataset.id = registro.id;
                panelDelete.dataset.etiqueta = registro.etiqueta || "";
                panelDelete.dataset.programasCount = registro.programas_count ?? 0;
            }
        }
    } else {
        panelTitle.textContent = "Nuevo - Menús";
        panelSubtitle.textContent = `Dentro de ${RESP_NOMBRE}`;
        panelNombre.value = "";
        panelEtiqueta.value = "";
        panelOrden.value = "";
        setIconoSeleccionado("");
        panelActivo.checked = true;
        if (panelDelete) panelDelete.hidden = true;
    }
    panelSubmit.textContent = "Guardar";
    aplicarEstadoPanel(modo);

    if (panel.getAttribute("data-open") === "true") {
        if (!cargando) panelNombre.focus();
        return;
    }

    panel.hidden = false;
    panelBackdrop.hidden = false;
    requestAnimationFrame(() => {
        panel.setAttribute("data-open", "true");
        panelBackdrop.setAttribute("data-open", "true");
        if (!cargando) panelNombre.focus();
    });
}

// Aplica estados deshabilitado/readonly según privilegios y modo (DESIGN_SYSTEM §11).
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
    panelForm.querySelectorAll(".icon-picker__item").forEach((el) => {
        el.disabled = !editable;
        if (tooltip) el.title = tooltip;
    });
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
}

async function abrirPanelEditar(id) {
    abrirPanel({ modo: "edit", cargando: true });
    try {
        const registro = await apiGet(`${MENU_API}${id}/`);
        abrirPanel({ modo: "edit", registro });
    } catch (e) {
        cerrarPanel();
        alert(`No se pudo cargar el menú: ${e.message}`);
    }
}

// Auto-llenar etiqueta a partir del nombre mientras se escribe (solo en alta).
panelNombre.addEventListener("input", () => {
    if (!state.panelPk && (panelEtiqueta.value === "" || panelEtiqueta.dataset.autofilled === "true")) {
        panelEtiqueta.value = panelNombre.value;
        panelEtiqueta.dataset.autofilled = "true";
    }
    if (panelNombre.value.trim()) panelSetFieldError("nombre", "");
});

panelEtiqueta.addEventListener("input", () => {
    panelEtiqueta.dataset.autofilled = "false";
    if (panelEtiqueta.value.trim()) panelSetFieldError("etiqueta", "");
});

panelOrden.addEventListener("input", () => {
    panelOrden.value = panelOrden.value.replace(/[^0-9]/g, "").slice(0, 2);
    panelSetFieldError("orden", "");
});

panelForm.addEventListener("submit", async (e) => {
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

    const nombre = panelNombre.value.trim();
    const etiqueta = panelEtiqueta.value.trim() || nombre;
    const ordenRaw = panelOrden.value.trim();
    const icono = panelIcono.value;
    const activo = panelActivo.checked;

    let valido = true;
    if (!nombre) {
        panelSetFieldError("nombre", "El nombre es obligatorio.");
        valido = false;
    }
    if (ordenRaw === "") {
        panelSetFieldError("orden", "El orden es obligatorio.");
        valido = false;
    } else {
        const n = Number(ordenRaw);
        if (Number.isNaN(n) || n < 1 || n > 99) {
            panelSetFieldError("orden", "El orden debe estar entre 1 y 99.");
            valido = false;
        }
    }
    if (!valido) return;

    panelSubmit.disabled = true;
    const textoOriginal = panelSubmit.textContent;
    panelSubmit.textContent = "Guardando...";

    try {
        const payload = {
            responsabilidad: RESP_ID,
            nombre,
            etiqueta,
            orden: Number(ordenRaw),
            icono,
            activo,
        };
        if (state.panelPk) {
            await apiPatch(`${MENU_API}${state.panelPk}/`, payload);
        } else {
            await apiPost(MENU_API, payload);
        }
        cerrarPanel();
        await cargarMenus({ keepSelectedId: state.panelPk });
    } catch (err) {
        if (err.body) {
            panelAplicarErroresDRF(err.body);
        } else {
            panelMostrarErrorGlobal(err.message || "Error al guardar.");
        }
    } finally {
        panelSubmit.disabled = false;
        panelSubmit.textContent = textoOriginal;
    }
});

panelClose.addEventListener("click", cerrarPanel);
panelCancel.addEventListener("click", cerrarPanel);

if (panelDelete) {
    panelDelete.addEventListener("click", () => {
        prepararBorradoMenu({
            id: Number(panelDelete.dataset.id),
            etiqueta: panelDelete.dataset.etiqueta || "",
            programasCount: Number(panelDelete.dataset.programasCount || 0),
        });
    });
}

// ---------------------------------------------------------------------------
// Lista de menús
// ---------------------------------------------------------------------------

function renderMenus() {
    listEl.innerHTML = "";
    if (state.menus.length === 0) {
        listEmptyEl.textContent = "Aún no hay menús. Crea el primero.";
        listEl.appendChild(listEmptyEl);
        return;
    }

    state.menus.forEach((m) => {
        const row = document.createElement("div");
        row.className = "row-select" + (m.id === state.selectedMenuId ? " is-active" : "");
        row.dataset.id = m.id;
        row.setAttribute("role", "option");
        row.setAttribute("aria-selected", m.id === state.selectedMenuId ? "true" : "false");
        const iconHtml = m.icono ? iconSvg(m.icono, 14) : "";
        const iconClass = iconHtml ? "row-select__icon" : "row-select__icon cell-icon-name__icon--empty";
        const programasCount = Number(m.programas_count ?? 0);
        const safeLabel = escapeHtml(m.etiqueta || m.nombre);
        let actionsHtml = "";
        if (PUEDE_MOD) {
            actionsHtml += `<button type="button" class="btn-icon" data-action="edit" data-id="${m.id}" title="Editar" aria-label="Editar ${safeLabel}">${ICON_EDIT}</button>`;
        }
        if (PUEDE_DEL) {
            actionsHtml += `<button type="button" class="btn-icon btn-icon--danger" data-action="delete" data-id="${m.id}" data-etiqueta="${safeLabel}" data-programas-count="${programasCount}" title="Eliminar" aria-label="Eliminar ${safeLabel}">${ICON_TRASH}</button>`;
        }
        row.innerHTML =
            `<span class="${iconClass}">${iconHtml}</span>` +
            `<div class="row-select__body">` +
            `<div class="row-select__title">${safeLabel}</div>` +
            `<div class="row-select__meta"><span class="mono">${programasCount}</span> programa${programasCount === 1 ? "" : "s"} · orden ${m.orden}${m.activo ? "" : " · <span style=\"color: var(--fg-subtle);\">inactivo</span>"}</div>` +
            `</div>` +
            `<div class="row-select__actions">${actionsHtml}</div>`;
        listEl.appendChild(row);
    });
}

listEl.addEventListener("click", (e) => {
    const btnEdit = e.target.closest('button[data-action="edit"]');
    if (btnEdit) {
        e.stopPropagation();
        abrirPanelEditar(Number(btnEdit.dataset.id));
        return;
    }
    const row = e.target.closest(".row-select");
    if (row) {
        seleccionarMenu(Number(row.dataset.id));
    }
});

async function cargarMenus({ keepSelectedId = null } = {}) {
    try {
        const params = new URLSearchParams();
        params.set("responsabilidad", String(RESP_ID));
        params.set("page_size", "1000");
        const data = await apiGet(`${MENU_API}?${params.toString()}`);
        state.menus = data.results || [];
        // Mantener selección si todavía existe; si no, limpiar.
        const stillSelected = keepSelectedId
            ? state.menus.find((m) => m.id === Number(keepSelectedId))
            : state.menus.find((m) => m.id === state.selectedMenuId);
        if (stillSelected) {
            state.selectedMenuId = stillSelected.id;
        } else {
            state.selectedMenuId = null;
        }
        renderMenus();
        actualizarDetalle();
    } catch (e) {
        console.error("Error cargando menús:", e);
        listEmptyEl.textContent = "Error al cargar los menús.";
    }
}

function seleccionarMenu(id) {
    if (state.selectedMenuId === id) return;
    state.selectedMenuId = id;
    renderMenus();
    actualizarDetalle();
}

// ---------------------------------------------------------------------------
// Detalle del menú seleccionado (sección derecha)
// ---------------------------------------------------------------------------

function actualizarDetalle() {
    const menu = state.menus.find((m) => m.id === state.selectedMenuId);
    if (!menu) {
        emptyEl.hidden = false;
        detailEl.hidden = true;
        return;
    }
    emptyEl.hidden = true;
    detailEl.hidden = false;

    detailIconEl.innerHTML = menu.icono ? iconSvg(menu.icono, 18) : "";
    detailTitleEl.textContent = menu.etiqueta || menu.nombre;
    const progCount = Number(menu.programas_count ?? 0);
    detailSubEl.textContent = `${progCount} programa${progCount === 1 ? "" : "s"} asignado${progCount === 1 ? "" : "s"} · orden ${menu.orden}`;

    cargarProgramasDelMenu();
}

if (btnEditarDetail) {
    btnEditarDetail.addEventListener("click", () => {
        if (state.selectedMenuId) abrirPanelEditar(state.selectedMenuId);
    });
}

// ---------------------------------------------------------------------------
// Grid de programas del menú
// ---------------------------------------------------------------------------

let progGridInit = false;

async function initProgGrid() {
    if (progGridInit) return;
    await customElements.whenDefined("smart-grid");
    state.progGrid = document.getElementById("mn-prog-grid");

    await new Promise((resolve) => requestAnimationFrame(resolve));

    state.progGrid.appearance = {
        alternationCount: 0,
        showRowHeader: false,
        showColumnLines: false,
        showRowLines: true,
        showToolbar: false,
        allowHover: true,
        autoShowColumnFilterButton: false,
    };
    state.progGrid.selection = { enabled: false };
    state.progGrid.sorting = { enabled: false };
    state.progGrid.filtering = { enabled: false };
    state.progGrid.editing = { enabled: false };
    state.progGrid.behavior = { columnResizeMode: "growAndShrink" };
    state.progGrid.paging = { enabled: false };
    state.progGrid.pager = { visible: false };

    state.progGrid.columns = [
        {
            label: "Orden",
            dataField: "orden",
            width: "16%",
            allowEdit: false,
            allowSort: false,
            allowFilter: false,
            formatFunction: (settings) => {
                const rowData = settings.row && settings.row.data ? settings.row.data : {};
                const idx = state.progItems.findIndex((p) => p.id === rowData.id);
                const last = state.progItems.length - 1;
                // Reorden requiere MOD (DESIGN_SYSTEM §11). Las flechas también se
                // deshabilitan en los extremos por UX.
                const upDisabled = idx <= 0 || !PUEDE_MOD;
                const downDisabled = idx >= last || !PUEDE_MOD;
                const upTitle = !PUEDE_MOD ? "Requiere privilegio MOD" : "Subir";
                const downTitle = !PUEDE_MOD ? "Requiere privilegio MOD" : "Bajar";
                settings.template =
                    `<div style="display: inline-flex; align-items: center; gap: 4px;">` +
                    `<button type="button" class="btn-icon" data-action="up" data-id="${rowData.id}" ${upDisabled ? "disabled" : ""} title="${upTitle}" aria-label="Subir">${ICON_UP}</button>` +
                    `<span class="mono text-mute" style="min-width: 22px; text-align: center;">${idx + 1}</span>` +
                    `<button type="button" class="btn-icon" data-action="down" data-id="${rowData.id}" ${downDisabled ? "disabled" : ""} title="${downTitle}" aria-label="Bajar">${ICON_DOWN}</button>` +
                    `</div>`;
            },
        },
        {
            label: "Programa",
            dataField: "programa_nombre",
            width: "34%",
            allowEdit: false,
            allowSort: false,
            allowFilter: false,
            formatFunction: (settings) => {
                const rowData = settings.row && settings.row.data ? settings.row.data : {};
                settings.template =
                    `<div>` +
                    `<div style="font-weight: 500; color: var(--fg-strong);">${escapeHtml(rowData.programa_nombre || "")}</div>` +
                    `<div class="mono text-xs text-mute">${escapeHtml(rowData.programa_clave || "")}</div>` +
                    `</div>`;
            },
        },
        {
            label: "Etiqueta",
            dataField: "etiqueta",
            width: "22%",
            allowEdit: false,
            allowSort: false,
            allowFilter: false,
        },
        {
            label: "Subprogramas",
            dataField: "subprogramas_count",
            width: "16%",
            cellsAlign: "right",
            allowEdit: false,
            allowSort: false,
            allowFilter: false,
            formatFunction: (settings) => {
                const n = Number(settings.value || 0);
                settings.template = n > 0
                    ? `<span class="mono">${n}</span> <span class="text-mute text-xs">sub</span>`
                    : `<span class="text-mute text-xs">—</span>`;
            },
        },
        {
            label: "Acciones",
            dataField: "id",
            width: "12%",
            allowEdit: false,
            allowSort: false,
            allowFilter: false,
            allowExport: false,
            cellsAlign: "right",
            formatFunction: (settings) => {
                const id = settings.value;
                const rowData = settings.row && settings.row.data ? settings.row.data : {};
                const etiqueta = escapeHtml(rowData.etiqueta || rowData.programa_nombre || "");
                const etiquetaAttr = escapeHtml(rowData.etiqueta || "");
                // Editar etiqueta y quitar programa = MOD (modifican el menú, no
                // alteran el catálogo global). DESIGN_SYSTEM §11 + mapa C.5.
                const disabled = PUEDE_MOD ? "" : "disabled";
                const editTitle = PUEDE_MOD ? "Editar etiqueta" : "Requiere privilegio MOD";
                const removeTitle = PUEDE_MOD ? "Quitar programa" : "Requiere privilegio MOD";
                settings.template =
                    `<div style="display: inline-flex; gap: 4px; justify-content: flex-end;">` +
                    `<button type="button" class="btn-icon" data-action="edit-prog-etiqueta" ` +
                    `data-id="${id}" data-etiqueta="${etiquetaAttr}" ` +
                    `title="${editTitle}" aria-label="Editar etiqueta de ${etiqueta}" ${disabled}>${ICON_EDIT}</button>` +
                    `<button type="button" class="btn-icon btn-icon--danger" data-action="remove-prog" ` +
                    `data-id="${id}" data-etiqueta="${etiqueta}" ` +
                    `title="${removeTitle}" aria-label="Quitar ${etiqueta}" ${disabled}>${ICON_TRASH}</button>` +
                    `</div>`;
            },
        },
    ];

    state.progGrid.addEventListener("click", async (e) => {
        const btnUp = e.target.closest('button[data-action="up"]');
        if (btnUp && !btnUp.disabled) {
            e.stopPropagation();
            await moverPrograma(Number(btnUp.dataset.id), -1);
            return;
        }
        const btnDown = e.target.closest('button[data-action="down"]');
        if (btnDown && !btnDown.disabled) {
            e.stopPropagation();
            await moverPrograma(Number(btnDown.dataset.id), 1);
            return;
        }
        const btnEditEtiqueta = e.target.closest('button[data-action="edit-prog-etiqueta"]');
        if (btnEditEtiqueta && !btnEditEtiqueta.disabled) {
            e.stopPropagation();
            abrirEditarEtiquetaModal({
                id: Number(btnEditEtiqueta.dataset.id),
                etiqueta: btnEditEtiqueta.dataset.etiqueta || "",
            });
            return;
        }
        const btnRemove = e.target.closest('button[data-action="remove-prog"]');
        if (btnRemove && !btnRemove.disabled) {
            e.stopPropagation();
            state.pendingRemoveProgId = Number(btnRemove.dataset.id);
            state.pendingRemoveProgEtiqueta = btnRemove.dataset.etiqueta || "";
            confirmRemoveProgText.textContent =
                `Quitar "${state.pendingRemoveProgEtiqueta}" del menú. ` +
                "El programa sigue en el catálogo y puede asignarse después a otro menú. " +
                "Los privilegios actuales de usuarios sobre este programa permanecen en BD.";
            confirmRemoveProgDialog.showModal();
        }
    });

    progGridInit = true;
}

state.progItems = [];

async function cargarProgramasDelMenu() {
    if (!state.selectedMenuId) return;
    await initProgGrid();
    try {
        const params = new URLSearchParams();
        params.set("menu", String(state.selectedMenuId));
        params.set("ordering", "orden");
        params.set("page_size", "1000");
        const data = await apiGet(`${MENU_PROG_API}?${params.toString()}`);
        state.progItems = data.results || [];
        state.progGrid.dataSource = new window.Smart.DataAdapter({
            dataSource: state.progItems,
            dataFields: [
                { name: "id", dataType: "number" },
                { name: "menu", dataType: "number" },
                { name: "programa", dataType: "number" },
                { name: "programa_nombre", dataType: "string" },
                { name: "programa_clave", dataType: "string" },
                { name: "programa_tipo", dataType: "number" },
                { name: "subprogramas_count", dataType: "number" },
                { name: "etiqueta", dataType: "string" },
                { name: "orden", dataType: "number" },
                { name: "activo", dataType: "boolean" },
            ],
        });
    } catch (e) {
        console.error("Error cargando programas del menú:", e);
    }
}

async function moverPrograma(id, delta) {
    const idx = state.progItems.findIndex((p) => p.id === id);
    if (idx < 0) return;
    const newIdx = idx + delta;
    if (newIdx < 0 || newIdx >= state.progItems.length) return;

    // Swap local primero (optimista) y recalcular órdenes 1..N consecutivos.
    const arr = [...state.progItems];
    [arr[idx], arr[newIdx]] = [arr[newIdx], arr[idx]];
    const ordering = arr.map((p, i) => ({ id: p.id, orden: i + 1 }));

    try {
        await apiPost(`${MENU_PROG_API}reordenar/`, { ordering });
        await cargarProgramasDelMenu();
        await cargarMenus({ keepSelectedId: state.selectedMenuId });
    } catch (e) {
        const msg = (e.body && e.body.detail) ? e.body.detail : e.message;
        alert(`No se pudo reordenar: ${msg}`);
    }
}

// ---------------------------------------------------------------------------
// Modal: agregar programa al menú
// ---------------------------------------------------------------------------

async function abrirAddProgModal() {
    if (!state.selectedMenuId) return;
    addProgError.hidden = true;
    addProgError.textContent = "";
    state.addProgPickedId = null;
    state.addProgPickedNombre = "";
    addProgEtiqueta.value = "";
    addProgConfirm.disabled = true;
    addProgSearch.value = "";
    addProgList.innerHTML = `<div style="padding: 24px 0; text-align: center; color: var(--fg-muted);">Cargando…</div>`;
    addProgModal.showModal();

    try {
        // Catálogo: Programas tipo PROGRAMA, activos.
        const params = new URLSearchParams();
        params.set("tipo", "0"); // PROGRAMA
        params.set("activo", "true");
        params.set("page_size", "1000");
        const dataProg = await apiGet(`${PROGRAMA_API}?${params.toString()}`);
        const allProgs = dataProg.results || [];

        // IDs de Programas ya asignados a CUALQUIER menú (globalmente).
        const params2 = new URLSearchParams();
        params2.set("page_size", "10000");
        const dataPivotes = await apiGet(`${MENU_PROG_API}?${params2.toString()}`);
        const asignados = new Set((dataPivotes.results || []).map((p) => p.programa));

        state.addProgCandidates = allProgs.filter((p) => !asignados.has(p.id));
        renderAddProgList("");
    } catch (e) {
        addProgList.innerHTML = `<div style="padding: 24px 0; text-align: center; color: var(--fg-muted);">Error al cargar el catálogo.</div>`;
    }
}

function renderAddProgList(query) {
    const q = (query || "").trim().toLowerCase();
    const filtrados = q
        ? state.addProgCandidates.filter(
              (p) =>
                  (p.nombre || "").toLowerCase().includes(q) ||
                  (p.clave || "").toLowerCase().includes(q),
          )
        : state.addProgCandidates;

    if (filtrados.length === 0) {
        const msg = state.addProgCandidates.length === 0
            ? "Todos los programas del catálogo ya están asignados a algún menú."
            : "Sin resultados.";
        addProgList.innerHTML = `<div style="padding: 24px 0; text-align: center; color: var(--fg-muted);">${msg}</div>`;
        return;
    }

    addProgList.innerHTML = filtrados
        .map((p) => {
            const active = p.id === state.addProgPickedId;
            const subN = Number(p.subprogramas_count || 0);
            return (
                `<label class="row-select${active ? " is-active" : ""}" data-id="${p.id}" data-nombre="${escapeHtml(p.nombre || "")}" style="cursor: pointer;">` +
                `<input type="radio" name="addprog" ${active ? "checked" : ""} data-id="${p.id}" data-nombre="${escapeHtml(p.nombre || "")}">` +
                `<div class="row-select__body">` +
                `<div class="row-select__title">${escapeHtml(p.nombre || "")}</div>` +
                `<div class="row-select__meta mono">${escapeHtml(p.clave || "")}${subN ? ` · ${subN} subprograma${subN === 1 ? "" : "s"}` : ""}</div>` +
                `</div>` +
                `</label>`
            );
        })
        .join("");
}

addProgList.addEventListener("change", (e) => {
    const radio = e.target.closest('input[type="radio"][name="addprog"]');
    if (!radio) return;
    state.addProgPickedId = Number(radio.dataset.id);
    state.addProgPickedNombre = radio.dataset.nombre || "";
    if (!addProgEtiqueta.value.trim()) {
        addProgEtiqueta.value = state.addProgPickedNombre;
    }
    addProgConfirm.disabled = false;
    renderAddProgList(addProgSearch.value);
});

addProgSearch.addEventListener("input", () => {
    renderAddProgList(addProgSearch.value);
});

addProgConfirm.addEventListener("click", async () => {
    if (!state.addProgPickedId || !state.selectedMenuId) return;
    const etiqueta = addProgEtiqueta.value.trim() || state.addProgPickedNombre;
    if (!etiqueta) {
        addProgError.textContent = "La etiqueta es obligatoria.";
        addProgError.hidden = false;
        return;
    }
    addProgConfirm.disabled = true;
    addProgError.hidden = true;
    try {
        // Siguiente orden = max(existente) + 1. Usar count + 1 falla cuando se
        // borra un item con orden bajo (ej. quedan 2,3,4 → count+1 = 4 choca
        // con UNIQUE(menu, orden)).
        const ordenes = state.progItems.map((p) => Number(p.orden) || 0);
        const nextOrden = (ordenes.length ? Math.max(...ordenes) : 0) + 1;
        await apiPost(MENU_PROG_API, {
            menu: state.selectedMenuId,
            programa: state.addProgPickedId,
            etiqueta,
            orden: nextOrden,
            activo: true,
        });
        addProgModal.close();
        await cargarProgramasDelMenu();
        await cargarMenus({ keepSelectedId: state.selectedMenuId });
    } catch (e) {
        const body = e.body || {};
        const msg = body.detail || body.programa || body.orden || body.etiqueta || e.message;
        addProgError.textContent = Array.isArray(msg) ? msg.join(" ") : String(msg);
        addProgError.hidden = false;
        addProgConfirm.disabled = false;
    }
});

if (btnAddProg) {
    btnAddProg.addEventListener("click", abrirAddProgModal);
}

// ---------------------------------------------------------------------------
// Modal: editar etiqueta del programa
// ---------------------------------------------------------------------------

function abrirEditarEtiquetaModal({ id, etiqueta }) {
    if (!PUEDE_MOD) return;
    state.pendingEditProgId = id;
    state.pendingEditProgEtiquetaOriginal = etiqueta || "";
    editProgEtiquetaInput.value = etiqueta || "";
    editProgEtiquetaError.hidden = true;
    editProgEtiquetaError.textContent = "";
    editProgEtiquetaConfirm.disabled = false;
    editProgEtiquetaDialog.showModal();
    requestAnimationFrame(() => {
        editProgEtiquetaInput.focus();
        editProgEtiquetaInput.select();
    });
}

editProgEtiquetaInput.addEventListener("input", () => {
    if (editProgEtiquetaInput.value.trim()) {
        editProgEtiquetaError.hidden = true;
        editProgEtiquetaError.textContent = "";
    }
});

editProgEtiquetaConfirm.addEventListener("click", async () => {
    if (!state.pendingEditProgId) return;
    const nueva = editProgEtiquetaInput.value.trim();
    if (!nueva) {
        editProgEtiquetaError.textContent = "La etiqueta es obligatoria.";
        editProgEtiquetaError.hidden = false;
        return;
    }
    if (nueva.length > 45) {
        editProgEtiquetaError.textContent = "Máximo 45 caracteres.";
        editProgEtiquetaError.hidden = false;
        return;
    }
    if (nueva === state.pendingEditProgEtiquetaOriginal) {
        editProgEtiquetaDialog.close();
        return;
    }
    editProgEtiquetaConfirm.disabled = true;
    editProgEtiquetaError.hidden = true;
    try {
        await apiPatch(`${MENU_PROG_API}${state.pendingEditProgId}/`, { etiqueta: nueva });
        editProgEtiquetaDialog.close();
        await cargarProgramasDelMenu();
        // Refresca el menú padre para que el sidebar dinámico recalcule.
        await cargarMenus({ keepSelectedId: state.selectedMenuId });
    } catch (err) {
        const body = err.body || {};
        const msg = body.detail || body.etiqueta || err.message;
        editProgEtiquetaError.textContent = Array.isArray(msg) ? msg.join(" ") : String(msg);
        editProgEtiquetaError.hidden = false;
        editProgEtiquetaConfirm.disabled = false;
    }
});

editProgEtiquetaDialog.addEventListener("close", () => {
    state.pendingEditProgId = null;
    state.pendingEditProgEtiquetaOriginal = "";
});

// ---------------------------------------------------------------------------
// Modal: confirmar quitar programa del menú
// ---------------------------------------------------------------------------

confirmRemoveProgDialog.addEventListener("close", async () => {
    if (confirmRemoveProgDialog.returnValue !== "confirm" || !state.pendingRemoveProgId) {
        state.pendingRemoveProgId = null;
        return;
    }
    const id = state.pendingRemoveProgId;
    state.pendingRemoveProgId = null;
    try {
        await apiDelete(`${MENU_PROG_API}${id}/`);
        await cargarProgramasDelMenu();
        await cargarMenus({ keepSelectedId: state.selectedMenuId });
    } catch (e) {
        const msg = (e.body && e.body.detail) ? e.body.detail : e.message;
        alert(`No se pudo quitar: ${msg}`);
    }
});

// ---------------------------------------------------------------------------
// Borrado de menú
// ---------------------------------------------------------------------------

function prepararBorradoMenu({ id, etiqueta, programasCount }) {
    state.pendingDeleteMenuId = id;
    if (programasCount > 0) {
        confirmDeleteMenuText.textContent =
            `El menú "${etiqueta}" tiene ${programasCount} programa${programasCount === 1 ? "" : "s"} asignado${programasCount === 1 ? "" : "s"}. ` +
            "Al eliminarlo se quitarán sus asignaciones (los Programas siguen en el catálogo). " +
            "Los privilegios actuales de usuarios sobre esos Programas permanecen en BD.";
    } else {
        confirmDeleteMenuText.textContent = `¿Confirmas la eliminación del menú "${etiqueta}"? No tiene programas asignados.`;
    }
    confirmDeleteMenuBtn.disabled = false;
    confirmDeleteMenuDialog.showModal();
}

confirmDeleteMenuDialog.addEventListener("close", async () => {
    if (confirmDeleteMenuDialog.returnValue !== "confirm" || !state.pendingDeleteMenuId) {
        state.pendingDeleteMenuId = null;
        return;
    }
    const id = state.pendingDeleteMenuId;
    state.pendingDeleteMenuId = null;
    try {
        await apiDelete(`${MENU_API}${id}/`);
        if (panel.getAttribute("data-open") === "true") cerrarPanel();
        if (state.selectedMenuId === id) state.selectedMenuId = null;
        await cargarMenus();
    } catch (e) {
        const msg = (e.body && e.body.detail) ? e.body.detail : e.message;
        alert(`No se pudo eliminar: ${msg}`);
    }
});

// ---------------------------------------------------------------------------
// Botones globales
// ---------------------------------------------------------------------------

if (btnNuevoHeader) {
    btnNuevoHeader.addEventListener("click", () => abrirPanel({ modo: "new" }));
}
if (btnNuevoFoot) {
    btnNuevoFoot.addEventListener("click", () => abrirPanel({ modo: "new" }));
}

// ---------------------------------------------------------------------------
// Init
// ---------------------------------------------------------------------------

cargarMenus();
