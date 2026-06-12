import { apiDelete, apiGet, apiPost, apiPatch } from "../../api.js";

const API_URL = "/api/generales/sucursales/";
const EMPRESAS_URL = "/api/generales/empresas/";

// SVGs inline (equivalentes a apps/dashboard/templatetags/oos_icons.py).
const ICON_SVG = (path, size = 14) =>
    `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" ` +
    `stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${path}</svg>`;

const ICON_EDIT = ICON_SVG(
    '<path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/>' +
    '<path d="m18.5 2.5 3 3L12 16l-4 1 1-4 9.5-9.5Z"/>'
);
const ICON_TRASH = ICON_SVG(
    '<path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/>' +
    '<path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>'
);

// Refs del DOM
const incluirInactivosCheck = document.getElementById("suc-incluir-inactivos");
const refreshBtn = document.getElementById("suc-refresh");
const exportBtn = document.getElementById("suc-export");
const btnNuevo = document.getElementById("suc-btn-nuevo");
const confirmDialog = document.getElementById("suc-confirm-delete");
const confirmText = document.getElementById("suc-confirm-text");
const counterValue = document.getElementById("suc-counter-value");

// Refs del slide panel
const panel = document.getElementById("suc-panel");
const panelBackdrop = document.getElementById("suc-panel-backdrop");
const panelTitle = document.getElementById("suc-panel-title");
const panelSubtitle = document.getElementById("suc-panel-subtitle");
const panelForm = document.getElementById("suc-panel-form");
const panelEmpresa = document.getElementById("suc-panel-empresa");
const panelClave = document.getElementById("suc-panel-clave");
const panelNombre = document.getElementById("suc-panel-nombre");
const panelTelefono = document.getElementById("suc-panel-telefono");
const panelActivo = document.getElementById("suc-panel-activo");
const panelSubmit = document.getElementById("suc-panel-submit");
const panelClose = document.getElementById("suc-panel-close");
const panelCancel = document.getElementById("suc-panel-cancel");
const panelDelete = document.getElementById("suc-panel-delete");
const panelGlobalError = document.getElementById("suc-panel-global-error");

// Privilegios del usuario (leídos del data-* del panel; ver DESIGN_SYSTEM §11).
const PUEDE_ALTA = panel.dataset.puedeAlta === "1";
const PUEDE_MOD = panel.dataset.puedeMod === "1";
const PUEDE_DEL = panel.dataset.puedeDel === "1";

const state = { pendingDeleteId: null, pendingDeleteClave: null, pendingDeleteNombre: null, panelPk: null };

let gridRef = null;
let empresasCargadas = false;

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

// ---------------------------------------------------------------------------
// Combo de empresas (multi-empresa: el backend ya filtra a las visibles)
// ---------------------------------------------------------------------------

async function cargarEmpresas() {
    if (empresasCargadas) return;
    const data = await apiGet(`${EMPRESAS_URL}?page_size=10000&activo=true`);
    const items = data.results || [];
    for (const emp of items) {
        const opt = document.createElement("option");
        opt.value = String(emp.id);
        opt.textContent = `${emp.clave} — ${emp.razon_social}`;
        panelEmpresa.appendChild(opt);
    }
    // Si el usuario solo ve una empresa, preseleccionarla.
    if (items.length === 1) {
        panelEmpresa.value = String(items[0].id);
    }
    empresasCargadas = true;
}

// ---------------------------------------------------------------------------
// Carga de datos (patrón estándar OOS: reasignar dataSource con un adapter nuevo)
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
                { name: "empresa_clave", dataType: "string" },
                { name: "clave", dataType: "string" },
                { name: "nombre", dataType: "string" },
                { name: "activo", dataType: "boolean" },
            ],
        });
    } catch (e) {
        console.error("Error cargando sucursales:", e);
        actualizarContador(0);
    }
}

// ---------------------------------------------------------------------------
// Slide panel: abrir/cerrar + alta/edición
// ---------------------------------------------------------------------------

function panelSetFieldError(field, message) {
    const errorEl = document.getElementById(`suc-panel-${field}-error`);
    if (!errorEl) return;
    const row = document.getElementById(`suc-panel-${field}`).closest(".form-row");
    if (message) {
        errorEl.textContent = message;
        errorEl.hidden = false;
        row.classList.add("has-error");
    } else {
        errorEl.hidden = true;
        errorEl.textContent = "";
        row.classList.remove("has-error");
    }
}

function panelLimpiarErrores() {
    ["empresa", "clave", "nombre", "telefono"].forEach((c) => panelSetFieldError(c, ""));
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
    ["empresa", "clave", "nombre", "telefono"].forEach((c) => {
        if (errors[c]) {
            panelSetFieldError(c, Array.isArray(errors[c]) ? errors[c].join(" ") : String(errors[c]));
        }
    });
}

async function abrirPanel({ modo, registro = null, cargando = false }) {
    panelLimpiarErrores();
    await cargarEmpresas();
    state.panelPk = registro ? registro.id : null;
    panelForm.dataset.pk = state.panelPk || "";

    const programaNombre = panel.dataset.programaNombre || "registro";

    if (modo === "edit") {
        panelTitle.textContent = `Edición - ${programaNombre}`;
        if (cargando || !registro) {
            panelSubtitle.textContent = "Cargando…";
            panelEmpresa.value = "";
            panelClave.value = "";
            panelNombre.value = "";
            panelTelefono.value = "";
            panelActivo.checked = false;
            panel.setAttribute("data-loading", "true");
            if (panelDelete) panelDelete.hidden = true;
        } else {
            panelSubtitle.textContent = registro.nombre || "";
            panelEmpresa.value = registro.empresa ? String(registro.empresa) : "";
            panelClave.value = registro.clave || "";
            panelNombre.value = registro.nombre || "";
            panelTelefono.value = registro.telefono || "";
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
        panelTitle.textContent = `Nueva - ${programaNombre}`;
        panelSubtitle.textContent = "";
        if (panelEmpresa.options.length !== 2) panelEmpresa.value = "";
        panelClave.value = "";
        panelNombre.value = "";
        panelTelefono.value = "";
        panelActivo.checked = true;
        panel.removeAttribute("data-loading");
        if (panelDelete) panelDelete.hidden = true;
    }
    panelSubmit.textContent = "Guardar";
    aplicarEstadoPanel(modo);

    if (panel.getAttribute("data-open") === "true") {
        if (!cargando) panelEmpresa.focus();
        return;
    }

    panel.hidden = false;
    panelBackdrop.hidden = false;
    requestAnimationFrame(() => {
        panel.setAttribute("data-open", "true");
        panelBackdrop.setAttribute("data-open", "true");
        if (!cargando) panelEmpresa.focus();
    });
}

// Aplica el estado deshabilitado/readonly según privilegios y modo (DESIGN_SYSTEM §11).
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
    await abrirPanel({ modo: "edit", cargando: true });
    try {
        const registro = await apiGet(`${API_URL}${id}/`);
        await abrirPanel({ modo: "edit", registro });
    } catch (e) {
        cerrarPanel();
        alert(`No se pudo cargar el registro: ${e.message}`);
    }
}

// Normalización en vivo de inputs
panelClave.addEventListener("input", () => {
    panelClave.value = panelClave.value.toUpperCase().replace(/\s+/g, "");
    if (panelClave.value.length >= 2) panelSetFieldError("clave", "");
});
panelNombre.addEventListener("input", () => {
    if (panelNombre.value.trim().length > 0) panelSetFieldError("nombre", "");
});
panelEmpresa.addEventListener("change", () => {
    if (panelEmpresa.value) panelSetFieldError("empresa", "");
});

// Submit del form del panel
panelForm.addEventListener("submit", async (e) => {
    e.preventDefault();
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

    const empresa = panelEmpresa.value;
    const clave = panelClave.value.trim().toUpperCase();
    const nombre = panelNombre.value.trim();
    const telefono = panelTelefono.value.trim();
    const activo = panelActivo.checked;

    let valido = true;
    if (!empresa) {
        panelSetFieldError("empresa", "Selecciona la empresa de la sucursal.");
        valido = false;
    }
    if (clave.length < 2) {
        panelSetFieldError("clave", "La clave debe tener al menos 2 caracteres.");
        valido = false;
    }
    if (!nombre) {
        panelSetFieldError("nombre", "El nombre es obligatorio.");
        valido = false;
    }
    if (!valido) return;

    panelSubmit.disabled = true;
    const textoOriginal = panelSubmit.textContent;
    panelSubmit.textContent = "Guardando...";

    try {
        const payload = { empresa: Number(empresa), clave, nombre, telefono, activo };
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

// Cerrar panel: SOLO X o Cancelar (decisión 2026-05-24).
panelClose.addEventListener("click", cerrarPanel);
panelCancel.addEventListener("click", cerrarPanel);

// Botón Eliminar dentro del panel (solo en edición)
if (panelDelete) {
    panelDelete.addEventListener("click", () => {
        state.pendingDeleteId = panelDelete.dataset.id;
        state.pendingDeleteClave = panelDelete.dataset.clave || "";
        state.pendingDeleteNombre = panelDelete.dataset.nombre || "";
        const identifier = state.pendingDeleteClave && state.pendingDeleteNombre
            ? `${state.pendingDeleteClave} — ${state.pendingDeleteNombre}`
            : state.pendingDeleteClave || state.pendingDeleteNombre || "";
        confirmText.textContent = `¿Confirmas la eliminación de "${identifier}"? Esta acción no se puede deshacer.`;
        confirmDialog.showModal();
    });
}

// Botón "+ Nueva" del page-header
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
    gridRef = document.getElementById("suc-grid");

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
            label: "Empresa",
            dataField: "empresa_clave",
            width: "16%",
            cellsAlign: "left",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
        },
        {
            label: "Clave",
            dataField: "clave",
            width: "14%",
            cellsAlign: "left",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
        },
        {
            label: "Nombre",
            dataField: "nombre",
            width: "52%",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
        },
        {
            label: "Activa",
            dataField: "activo",
            width: "10%",
            allowEdit: false,
            allowSort: false,
            allowFilter: false,
            formatFunction: (settings) => {
                const v = settings.value;
                settings.value = v ? "Activa" : "Inactiva";
                settings.template = v
                    ? `<span class="pill pill--active">Activa</span>`
                    : `<span class="pill pill--inactive">Inactiva</span>`;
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
                let html =
                    `<button type="button" class="btn-icon" data-action="edit" ` +
                    `data-id="${id}" title="Editar" aria-label="Editar ${clave}">${ICON_EDIT}</button>`;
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
            const identifier = state.pendingDeleteClave && state.pendingDeleteNombre
                ? `${state.pendingDeleteClave} — ${state.pendingDeleteNombre}`
                : state.pendingDeleteClave || state.pendingDeleteNombre || "";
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

// Recargar al cambiar filtros globales o presionar refrescar
incluirInactivosCheck.addEventListener("change", cargarDatos);
refreshBtn.addEventListener("click", cargarDatos);

// Confirmación de eliminación: borra y recarga
confirmDialog.addEventListener("close", async () => {
    if (confirmDialog.returnValue !== "confirm" || !state.pendingDeleteId) return;
    const id = state.pendingDeleteId;
    state.pendingDeleteId = null;
    try {
        await apiDelete(`${API_URL}${id}/`);
        if (panel.getAttribute("data-open") === "true") {
            cerrarPanel();
        }
        await cargarDatos();
    } catch (e) {
        const msg = (e.body && e.body.detail) ? e.body.detail : e.message;
        alert(msg);
    }
});

// Export a Excel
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
