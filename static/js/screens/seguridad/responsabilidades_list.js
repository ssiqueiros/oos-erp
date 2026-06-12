import { apiDelete, apiGet, apiPatch, apiPost } from "../../api.js";

const API_URL = "/api/seguridad/responsabilidades/";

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
const ICON_MENUS = ICON_SVG('<path d="M3 6h13M3 12h13M3 18h13M20 6h.01M20 12h.01M20 18h.01"/>');
const ICON_KEY = ICON_SVG(
    '<circle cx="8" cy="15" r="4"/>' +
    '<path d="m10.85 12.15 8.15-8.15"/>' +
    '<path d="m16 7 3 3"/>' +
    '<path d="m19 4 2 2"/>'
);

// Refs del DOM
const incluirInactivosCheck = document.getElementById("rs-incluir-inactivos");
const refreshBtn = document.getElementById("rs-refresh");
const exportBtn = document.getElementById("rs-export");
const btnNuevo = document.getElementById("rs-btn-nuevo");
const confirmDialog = document.getElementById("rs-confirm-delete");
const confirmText = document.getElementById("rs-confirm-text");
const counterValue = document.getElementById("rs-counter-value");

// Refs del slide panel
const panel = document.getElementById("rs-panel");
const panelBackdrop = document.getElementById("rs-panel-backdrop");
const panelTitle = document.getElementById("rs-panel-title");
const panelSubtitle = document.getElementById("rs-panel-subtitle");
const panelForm = document.getElementById("rs-panel-form");
const panelNombre = document.getElementById("rs-panel-nombre");
const panelDescripcion = document.getElementById("rs-panel-descripcion");
const panelOrden = document.getElementById("rs-panel-orden");
const panelIcono = document.getElementById("rs-panel-icono");
const panelIconoPicker = document.getElementById("rs-panel-icono-picker");
const panelActivo = document.getElementById("rs-panel-activo");
const panelSubmit = document.getElementById("rs-panel-submit");
const panelClose = document.getElementById("rs-panel-close");
const panelCancel = document.getElementById("rs-panel-cancel");
const panelDelete = document.getElementById("rs-panel-delete");
const panelGlobalError = document.getElementById("rs-panel-global-error");

// Privilegios del usuario (ver DESIGN_SYSTEM §11).
const PUEDE_ALTA = panel.dataset.puedeAlta === "1";
const PUEDE_MOD = panel.dataset.puedeMod === "1";
const PUEDE_DEL = panel.dataset.puedeDel === "1";

const state = {
    pendingDeleteId: null,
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

// ---------------------------------------------------------------------------
// Icon picker — sincroniza el hidden input con el estado visual del grid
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
    // Toggle: clic en el ícono ya activo lo desmarca.
    const yaActivo = btn.dataset.icon === panelIcono.value;
    setIconoSeleccionado(yaActivo ? "" : btn.dataset.icon);
    panelSetFieldError("icono", "");
});

// Mapa nombre→SVG construido desde el icon-picker del slide panel.
// Permite renderizar el ícono en el grid sin duplicar los paths SVG en JS.
const ICON_SVG_MAP = (() => {
    const map = {};
    panelIconoPicker.querySelectorAll(".icon-picker__item").forEach((btn) => {
        const name = btn.dataset.icon;
        const svg = btn.querySelector("svg");
        if (name && svg) map[name] = svg.outerHTML;
    });
    return map;
})();

function renderNombreCelda(nombre, icono) {
    const safeNombre = escapeHtml(nombre || "");
    const svg = icono && ICON_SVG_MAP[icono] ? ICON_SVG_MAP[icono] : "";
    const iconClass = svg ? "cell-icon-name__icon" : "cell-icon-name__icon cell-icon-name__icon--empty";
    return (
        `<div class="cell-icon-name">` +
        `<span class="${iconClass}">${svg}</span>` +
        `<span class="cell-icon-name__text">${safeNombre}</span>` +
        `</div>`
    );
}

// Arma el mensaje del modal de confirmación de borrado. Política conservadora:
// solo permite borrar si la Responsabilidad está completamente vacía. Si tiene
// cualquier dato asociado, deshabilita el botón confirmar y explica qué bloquea.
function armarMensajeBorrado(nombre, usuariosCount, menusCount, programasCount) {
    const partes = [];
    if (usuariosCount > 0) {
        partes.push(`${usuariosCount} ${usuariosCount === 1 ? "usuario" : "usuarios"}`);
    }
    if (menusCount > 0) {
        partes.push(`${menusCount} ${menusCount === 1 ? "menú" : "menús"}`);
    }
    if (programasCount > 0) {
        partes.push(
            `${programasCount} ${programasCount === 1 ? "programa asignado" : "programas asignados"}`,
        );
    }

    if (partes.length === 0) {
        return {
            text: `¿Confirmas la eliminación de "${nombre}"? Esta acción no se puede deshacer.`,
            disabled: false,
        };
    }

    let detalle;
    if (partes.length === 1) detalle = partes[0];
    else if (partes.length === 2) detalle = partes.join(" y ");
    else detalle = partes.slice(0, -1).join(", ") + " y " + partes[partes.length - 1];

    return {
        text:
            `No se puede eliminar "${nombre}": tiene ${detalle}. ` +
            "Quita primero todo el contenido y vuelve a intentarlo.",
        disabled: true,
    };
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
                { name: "nombre", dataType: "string" },
                { name: "descripcion", dataType: "string" },
                { name: "orden", dataType: "number" },
                { name: "icono", dataType: "string" },
                { name: "menus_count", dataType: "number" },
                { name: "programas_count", dataType: "number" },
                { name: "usuarios_count", dataType: "number" },
                { name: "activo", dataType: "boolean" },
            ],
        });
    } catch (e) {
        console.error("Error cargando responsabilidades:", e);
        actualizarContador(0);
    }
}

// ---------------------------------------------------------------------------
// Slide panel
// ---------------------------------------------------------------------------

function panelSetFieldError(field, message) {
    const errorEl = document.getElementById(`rs-panel-${field}-error`);
    const inputEl = document.getElementById(`rs-panel-${field}`);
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
    panelSetFieldError("nombre", "");
    panelSetFieldError("descripcion", "");
    panelSetFieldError("orden", "");
    panelSetFieldError("icono", "");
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
    const fields = ["nombre", "descripcion", "orden", "icono"];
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
            panelNombre.value = "";
            panelDescripcion.value = "";
            panelOrden.value = "";
            setIconoSeleccionado("");
            panelActivo.checked = false;
            panel.setAttribute("data-loading", "true");
            if (panelDelete) panelDelete.hidden = true;
        } else {
            panelSubtitle.textContent = registro.nombre || "";
            panelNombre.value = registro.nombre || "";
            panelDescripcion.value = registro.descripcion || "";
            panelOrden.value = registro.orden ?? "";
            setIconoSeleccionado(registro.icono || "");
            panelActivo.checked = Boolean(registro.activo);
            panel.removeAttribute("data-loading");
            if (panelDelete) {
                panelDelete.hidden = false;
                panelDelete.dataset.id = registro.id;
                panelDelete.dataset.nombre = registro.nombre || "";
                panelDelete.dataset.usuariosCount = registro.usuarios_count ?? 0;
                panelDelete.dataset.menusCount = registro.menus_count ?? 0;
                panelDelete.dataset.programasCount = registro.programas_count ?? 0;
            }
        }
    } else {
        panelTitle.textContent = `Nuevo - ${programaNombre}`;
        panelSubtitle.textContent = "";
        panelNombre.value = "";
        panelDescripcion.value = "";
        panelOrden.value = "";
        setIconoSeleccionado("");
        panelActivo.checked = true;
        panel.removeAttribute("data-loading");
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
// El icon-picker también queda deshabilitado para que el usuario sin MOD no
// pueda cambiar el ícono.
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
        const registro = await apiGet(`${API_URL}${id}/`);
        abrirPanel({ modo: "edit", registro });
    } catch (e) {
        cerrarPanel();
        alert(`No se pudo cargar el registro: ${e.message}`);
    }
}

// Normalización en vivo
panelNombre.addEventListener("input", () => {
    if (panelNombre.value.trim().length >= 3) panelSetFieldError("nombre", "");
});
panelOrden.addEventListener("input", () => {
    panelOrden.value = panelOrden.value.replace(/[^0-9]/g, "").slice(0, 2);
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

    const nombre = panelNombre.value.trim();
    const descripcion = panelDescripcion.value.trim();
    const ordenRaw = panelOrden.value.trim();
    const icono = panelIcono.value;
    const activo = panelActivo.checked;

    let valido = true;
    if (nombre.length < 3) {
        panelSetFieldError("nombre", "El nombre debe tener al menos 3 caracteres.");
        valido = false;
    }
    if (ordenRaw === "") {
        panelSetFieldError("orden", "El orden es obligatorio.");
        valido = false;
    } else {
        const ordenNum = Number(ordenRaw);
        if (Number.isNaN(ordenNum) || ordenNum < 1 || ordenNum > 99) {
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
            nombre,
            descripcion,
            orden: Number(ordenRaw),
            icono,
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

// Cerrar panel: SOLO X o Cancelar (patrón OOS).
panelClose.addEventListener("click", cerrarPanel);
panelCancel.addEventListener("click", cerrarPanel);

if (panelDelete) {
    panelDelete.addEventListener("click", () => {
        state.pendingDeleteId = panelDelete.dataset.id;
        state.pendingDeleteNombre = panelDelete.dataset.nombre || "";
        const usuariosCount = Number(panelDelete.dataset.usuariosCount || 0);
        const menusCount = Number(panelDelete.dataset.menusCount || 0);
        const programasCount = Number(panelDelete.dataset.programasCount || 0);
        const msg = armarMensajeBorrado(
            state.pendingDeleteNombre,
            usuariosCount,
            menusCount,
            programasCount,
        );
        confirmText.textContent = msg.text;
        document.getElementById("rs-confirm-btn").disabled = msg.disabled;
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
    gridRef = document.getElementById("rs-grid");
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
            label: "Orden",
            dataField: "orden",
            width: "8%",
            cellsAlign: "right",
            allowEdit: false,
            allowSort: true,
            allowFilter: false,
        },
        {
            label: "Nombre",
            dataField: "nombre",
            width: "24%",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
            formatFunction: (settings) => {
                const rowData = settings.row && settings.row.data ? settings.row.data : {};
                settings.template = renderNombreCelda(rowData.nombre, rowData.icono);
            },
        },
        {
            label: "Icono",
            dataField: "icono",
            width: "12%",
            allowEdit: false,
            allowSort: false,
            allowFilter: false,
            formatFunction: (settings) => {
                const v = settings.value || "";
                settings.template = v
                    ? `<span class="mono text-xs text-mute">${escapeHtml(v)}</span>`
                    : `<span class="text-xs text-mute">—</span>`;
            },
        },
        {
            label: "Menús",
            dataField: "menus_count",
            width: "10%",
            cellsAlign: "right",
            allowEdit: false,
            allowSort: true,
            allowFilter: false,
        },
        {
            label: "Programas",
            dataField: "programas_count",
            width: "12%",
            cellsAlign: "right",
            allowEdit: false,
            allowSort: true,
            allowFilter: false,
        },
        {
            label: "Usuarios",
            dataField: "usuarios_count",
            width: "10%",
            cellsAlign: "right",
            allowEdit: false,
            allowSort: true,
            allowFilter: false,
        },
        {
            label: "Estatus",
            dataField: "activo",
            width: "12%",
            allowEdit: false,
            allowSort: true,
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
            width: "12%",
            freeze: "far",
            allowEdit: false,
            allowSort: false,
            allowFilter: false,
            allowExport: false,
            cellsAlign: "right",
            formatFunction: (settings) => {
                const id = settings.value;
                const rowData = settings.row && settings.row.data ? settings.row.data : {};
                const nombre = escapeHtml(rowData.nombre || "");
                const usuariosCount = rowData.usuarios_count ?? 0;
                // Los 4 íconos siempre se renderizan; DEL es el único que se
                // deshabilita por privilegio (CONS basta para los 3 primeros;
                // ver DESIGN_SYSTEM §11.5).
                let html =
                    `<button type="button" class="btn-icon" data-action="edit" data-id="${id}" ` +
                    `title="Editar datos" aria-label="Editar ${nombre}">${ICON_EDIT}</button>` +
                    `<button type="button" class="btn-icon" data-action="privilegios" data-id="${id}" ` +
                    `title="Privilegios" aria-label="Privilegios de ${nombre}">${ICON_KEY}</button>` +
                    `<button type="button" class="btn-icon" data-action="menus" data-id="${id}" ` +
                    `title="Administrar menús" aria-label="Menús de ${nombre}">${ICON_MENUS}</button>`;
                const delDisabled = PUEDE_DEL ? "" : "disabled";
                const delTitle = PUEDE_DEL ? "Eliminar" : "Requiere privilegio DEL";
                html +=
                    `<button type="button" class="btn-icon btn-icon--danger" data-action="delete" data-id="${id}" ` +
                    `data-nombre="${nombre}" data-usuarios-count="${usuariosCount}" ` +
                    `title="${delTitle}" aria-label="Eliminar ${nombre}" ${delDisabled}>${ICON_TRASH}</button>`;
                settings.template = html;
            },
        },
    ];

    gridRef.addEventListener("click", (e) => {
        const btnDel = e.target.closest('button[data-action="delete"]');
        if (btnDel) {
            e.stopPropagation();
            state.pendingDeleteId = btnDel.dataset.id;
            state.pendingDeleteNombre = btnDel.dataset.nombre || "";
            const usuariosCount = Number(btnDel.dataset.usuariosCount || 0);
            if (usuariosCount > 0) {
                const lbl = usuariosCount === 1 ? "usuario asignado" : "usuarios asignados";
                confirmText.textContent =
                    `No se puede eliminar "${state.pendingDeleteNombre}": tiene ${usuariosCount} ${lbl}. ` +
                    "Quita primero a todos los usuarios y vuelve a intentarlo.";
                document.getElementById("rs-confirm-btn").disabled = true;
            } else {
                confirmText.textContent = `¿Confirmas la eliminación de "${state.pendingDeleteNombre}"? Esta acción no se puede deshacer.`;
                document.getElementById("rs-confirm-btn").disabled = false;
            }
            confirmDialog.showModal();
            return;
        }
        const btnEdit = e.target.closest('button[data-action="edit"]');
        if (btnEdit) {
            e.stopPropagation();
            abrirPanelEditar(btnEdit.dataset.id);
            return;
        }
        const btnMenus = e.target.closest('button[data-action="menus"]');
        if (btnMenus) {
            e.stopPropagation();
            window.location.href = `/seguridad/responsabilidades/${btnMenus.dataset.id}/menus/`;
            return;
        }
        const btnPriv = e.target.closest('button[data-action="privilegios"]');
        if (btnPriv) {
            e.stopPropagation();
            window.location.href = `/seguridad/responsabilidades/${btnPriv.dataset.id}/`;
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
