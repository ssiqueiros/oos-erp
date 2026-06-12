import { apiDelete, apiGet, apiPost, apiPatch } from "../../api.js";

const API_URL = "/api/seguridad/privilegios/";

// SVGs inline para botones de Editar/Eliminar de la columna Acciones.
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

// Refs del DOM
const incluirInactivosCheck = document.getElementById("pr-incluir-inactivos");
const refreshBtn = document.getElementById("pr-refresh");
const exportBtn = document.getElementById("pr-export");
const btnNuevo = document.getElementById("pr-btn-nuevo");
const confirmDialog = document.getElementById("pr-confirm-delete");
const confirmText = document.getElementById("pr-confirm-text");
const counterValue = document.getElementById("pr-counter-value");

// Refs del slide panel
const panel = document.getElementById("pr-panel");
const panelBackdrop = document.getElementById("pr-panel-backdrop");
const panelTitle = document.getElementById("pr-panel-title");
const panelSubtitle = document.getElementById("pr-panel-subtitle");
const panelForm = document.getElementById("pr-panel-form");
const panelClave = document.getElementById("pr-panel-clave");
const panelNombre = document.getElementById("pr-panel-nombre");
const panelOrden = document.getElementById("pr-panel-orden");
const panelBase = document.getElementById("pr-panel-base");
const panelActivo = document.getElementById("pr-panel-activo");
const panelSubmit = document.getElementById("pr-panel-submit");
const panelClose = document.getElementById("pr-panel-close");
const panelCancel = document.getElementById("pr-panel-cancel");
const panelDelete = document.getElementById("pr-panel-delete");
const panelGlobalError = document.getElementById("pr-panel-global-error");

// Privilegios del usuario (ver DESIGN_SYSTEM §11).
const PUEDE_ALTA = panel.dataset.puedeAlta === "1";
const PUEDE_MOD = panel.dataset.puedeMod === "1";
const PUEDE_DEL = panel.dataset.puedeDel === "1";

const state = {
    pendingDeleteId: null,
    pendingDeleteClave: null,
    pendingDeleteNombre: null,
    panelPk: null,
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

function identifierParaConfirmacion(clave, nombre) {
    return clave && nombre ? `${clave} — ${nombre}` : clave || nombre || "";
}

// ---------------------------------------------------------------------------
// Carga de datos
// ---------------------------------------------------------------------------

async function cargarDatos() {
    if (!gridRef) return;
    try {
        const params = new URLSearchParams();
        params.set("page_size", "10000");
        if (!incluirInactivosCheck.checked) {
            params.set("activo", "true");
        }
        const data = await apiGet(`${API_URL}?${params.toString()}`);
        const items = data.results || [];
        actualizarContador(data.count || items.length);
        gridRef.dataSource = new window.Smart.DataAdapter({
            dataSource: items,
            dataFields: [
                { name: "id", dataType: "number" },
                { name: "clave", dataType: "string" },
                { name: "nombre", dataType: "string" },
                { name: "base", dataType: "boolean" },
                { name: "orden", dataType: "number" },
                { name: "activo", dataType: "boolean" },
            ],
        });
    } catch (e) {
        console.error("Error cargando privilegios:", e);
        actualizarContador(0);
    }
}

// ---------------------------------------------------------------------------
// Slide panel
// ---------------------------------------------------------------------------

function panelSetFieldError(field, message) {
    const errorEl = document.getElementById(`pr-panel-${field}-error`);
    const inputEl = document.getElementById(`pr-panel-${field}`);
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
    panelSetFieldError("clave", "");
    panelSetFieldError("nombre", "");
    panelSetFieldError("orden", "");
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
    const fields = ["clave", "nombre", "orden"];
    for (const f of fields) {
        if (errors[f]) {
            panelSetFieldError(f, Array.isArray(errors[f]) ? errors[f].join(" ") : String(errors[f]));
        }
    }
}

function abrirPanel({ modo, registro = null, cargando = false }) {
    panelLimpiarErrores();
    state.panelPk = registro ? registro.id : null;
    panelForm.dataset.pk = state.panelPk || "";

    const programaNombre = panel.dataset.programaNombre || "registro";

    if (modo === "edit") {
        panelTitle.textContent = `Edición - ${programaNombre}`;
        if (cargando || !registro) {
            panelSubtitle.textContent = "Cargando…";
            panelClave.value = "";
            panelNombre.value = "";
            panelOrden.value = "";
            panelBase.checked = false;
            panelActivo.checked = false;
            panel.setAttribute("data-loading", "true");
            if (panelDelete) panelDelete.hidden = true;
        } else {
            panelSubtitle.textContent = registro.nombre || "";
            panelClave.value = registro.clave || "";
            panelNombre.value = registro.nombre || "";
            panelOrden.value = registro.orden ?? "";
            panelBase.checked = Boolean(registro.base);
            panelActivo.checked = Boolean(registro.activo);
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
        panelSubtitle.textContent = "";
        panelClave.value = "";
        panelNombre.value = "";
        panelOrden.value = "";
        panelBase.checked = false;
        panelActivo.checked = true;
        panel.removeAttribute("data-loading");
        if (panelDelete) panelDelete.hidden = true;
    }
    panelSubmit.textContent = "Guardar";
    aplicarEstadoPanel(modo);

    if (panel.getAttribute("data-open") === "true") {
        if (!cargando) panelClave.focus();
        return;
    }

    panel.hidden = false;
    panelBackdrop.hidden = false;
    requestAnimationFrame(() => {
        panel.setAttribute("data-open", "true");
        panelBackdrop.setAttribute("data-open", "true");
        if (!cargando) panelClave.focus();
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
        const registro = await apiGet(`${API_URL}${id}/`);
        abrirPanel({ modo: "edit", registro });
    } catch (e) {
        cerrarPanel();
        alert(`No se pudo cargar el registro: ${e.message}`);
    }
}

// Normalización en vivo
panelClave.addEventListener("input", () => {
    panelClave.value = panelClave.value.toUpperCase().replace(/\s+/g, "");
    if (panelClave.value.length >= 3) panelSetFieldError("clave", "");
});
panelNombre.addEventListener("input", () => {
    if (panelNombre.value.trim().length > 0) panelSetFieldError("nombre", "");
});
panelOrden.addEventListener("input", () => {
    panelOrden.value = panelOrden.value.replace(/[^0-9]/g, "").slice(0, 5);
    panelSetFieldError("orden", "");
});

// Submit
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

    const clave = panelClave.value.trim().toUpperCase();
    const nombre = panelNombre.value.trim();
    const ordenRaw = panelOrden.value.trim();
    const base = panelBase.checked;
    const activo = panelActivo.checked;

    let valido = true;
    if (clave.length < 3) {
        panelSetFieldError("clave", "La clave debe tener al menos 3 caracteres.");
        valido = false;
    }
    if (!nombre) {
        panelSetFieldError("nombre", "El nombre es obligatorio.");
        valido = false;
    }
    if (ordenRaw !== "" && (Number.isNaN(Number(ordenRaw)) || Number(ordenRaw) < 0)) {
        panelSetFieldError("orden", "Debe ser un entero mayor o igual a 0.");
        valido = false;
    }
    if (!valido) return;

    panelSubmit.disabled = true;
    const textoOriginal = panelSubmit.textContent;
    panelSubmit.textContent = "Guardando...";

    try {
        const payload = {
            clave,
            nombre,
            orden: ordenRaw === "" ? 0 : Number(ordenRaw),
            base,
            activo,
        };
        if (state.panelPk) {
            await apiPatch(`${API_URL}${state.panelPk}/`, payload);
        } else {
            await apiPost(API_URL, payload);
        }
        cerrarPanel();
        await cargarDatos();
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

// Cerrar panel: SOLO X o Cancelar (decisión patrón OOS).
panelClose.addEventListener("click", cerrarPanel);
panelCancel.addEventListener("click", cerrarPanel);

if (panelDelete) {
    panelDelete.addEventListener("click", () => {
        state.pendingDeleteId = panelDelete.dataset.id;
        state.pendingDeleteClave = panelDelete.dataset.clave || "";
        state.pendingDeleteNombre = panelDelete.dataset.nombre || "";
        const identifier = identifierParaConfirmacion(
            state.pendingDeleteClave,
            state.pendingDeleteNombre
        );
        confirmText.textContent = `¿Confirmas la eliminación de "${identifier}"? Esta acción no se puede deshacer.`;
        confirmDialog.showModal();
    });
}

if (btnNuevo) {
    btnNuevo.addEventListener("click", () => abrirPanel({ modo: "new" }));
}

// Deep-link: ?nuevo=1 o ?editar=<id>
const urlParams = new URLSearchParams(window.location.search);
if (urlParams.get("nuevo") === "1") {
    abrirPanel({ modo: "new" });
} else if (urlParams.get("editar")) {
    abrirPanelEditar(urlParams.get("editar"));
}

// ---------------------------------------------------------------------------
// Inicialización del grid
// ---------------------------------------------------------------------------

async function initGrid() {
    await customElements.whenDefined("smart-grid");
    gridRef = document.getElementById("pr-grid");
    puedeModRef = gridRef.dataset.puedeMod === "1";
    puedeDelRef = gridRef.dataset.puedeDel === "1";

    await new Promise((resolve) => requestAnimationFrame(resolve));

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
            width: "18%",
            cellsAlign: "left",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
        },
        {
            label: "Nombre",
            dataField: "nombre",
            width: "37%",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
        },
        {
            label: "Base",
            dataField: "base",
            width: "13%",
            allowEdit: false,
            allowSort: true,
            allowFilter: false,
            formatFunction: (settings) => {
                const v = settings.value;
                settings.value = v ? "Sí" : "No";
                settings.template = v
                    ? `<span class="pill pill--active">Sí</span>`
                    : `<span class="pill pill--inactive">No</span>`;
            },
        },
        {
            label: "Orden",
            dataField: "orden",
            width: "12%",
            cellsAlign: "right",
            allowEdit: false,
            allowSort: true,
            allowFilter: false,
        },
        {
            label: "Activo",
            dataField: "activo",
            width: "12%",
            allowEdit: false,
            allowSort: false,
            allowFilter: false,
            formatFunction: (settings) => {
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
            formatFunction: (settings) => {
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

    gridRef.addEventListener("click", (e) => {
        const btnDel = e.target.closest('button[data-action="delete"]');
        if (btnDel) {
            e.stopPropagation();
            state.pendingDeleteId = btnDel.dataset.id;
            state.pendingDeleteClave = btnDel.dataset.clave || "";
            state.pendingDeleteNombre = btnDel.dataset.nombre || "";
            const identifier = identifierParaConfirmacion(
                state.pendingDeleteClave,
                state.pendingDeleteNombre
            );
            confirmText.textContent = `¿Confirmas la eliminación de "${identifier}"? Esta acción no se puede deshacer.`;
            confirmDialog.showModal();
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

confirmDialog.addEventListener("close", async () => {
    if (confirmDialog.returnValue !== "confirm" || !state.pendingDeleteId) return;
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
        try {
            gridRef.exportData("xlsx");
        } catch (err) {
            console.error("Error al exportar:", err);
            alert("No se pudo exportar.");
        }
    });
}

initGrid();
