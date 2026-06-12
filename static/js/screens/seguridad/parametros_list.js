import { apiDelete, apiGet, apiPost, apiPatch } from "../../api.js";

const API_URL = "/api/seguridad/parametros/";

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

// Mapping de tipo_dato a label legible para la columna y para mensajes.
const TIPO_DATO_LABELS = {
    string: "Texto",
    int: "Entero",
    bool: "Booleano",
    json: "JSON",
    duration: "Duración",
};

// Refs del DOM
const incluirInactivosCheck = document.getElementById("pa-incluir-inactivos");
const refreshBtn = document.getElementById("pa-refresh");
const exportBtn = document.getElementById("pa-export");
const btnNuevo = document.getElementById("pa-btn-nuevo");
const confirmDialog = document.getElementById("pa-confirm-delete");
const confirmText = document.getElementById("pa-confirm-text");
const counterValue = document.getElementById("pa-counter-value");

// Refs del slide panel
const panel = document.getElementById("pa-panel");
const panelBackdrop = document.getElementById("pa-panel-backdrop");
const panelTitle = document.getElementById("pa-panel-title");
const panelSubtitle = document.getElementById("pa-panel-subtitle");
const panelForm = document.getElementById("pa-panel-form");
const panelClave = document.getElementById("pa-panel-clave");
const panelNombre = document.getElementById("pa-panel-nombre");
const panelDescripcion = document.getElementById("pa-panel-descripcion");
const panelTipoDato = document.getElementById("pa-panel-tipo_dato");
const panelValor = document.getElementById("pa-panel-valor");
const panelValorInput = document.getElementById("pa-panel-valor-input");
const panelValorBoolWrap = document.getElementById("pa-panel-valor-bool-wrap");
const panelValorBool = document.getElementById("pa-panel-valor-bool");
const panelValorBoolLabel = document.getElementById("pa-panel-valor-bool-label");
const panelValorHelp = document.getElementById("pa-panel-valor-help");
const panelCategoria = document.getElementById("pa-panel-categoria");
const panelActivo = document.getElementById("pa-panel-activo");
const panelSubmit = document.getElementById("pa-panel-submit");
const panelClose = document.getElementById("pa-panel-close");
const panelCancel = document.getElementById("pa-panel-cancel");
const panelDelete = document.getElementById("pa-panel-delete");
const panelGlobalError = document.getElementById("pa-panel-global-error");

// Privilegios del usuario (ver DESIGN_SYSTEM §11).
const PUEDE_ALTA = panel.dataset.puedeAlta === "1";
const PUEDE_MOD = panel.dataset.puedeMod === "1";
const PUEDE_DEL = panel.dataset.puedeDel === "1";

// ISO 8601 duration — debe coincidir con _ISO_DURATION_RE del serializer.
const ISO_DURATION_RE = /^P(?:\d+Y)?(?:\d+M)?(?:\d+D)?(?:T(?:\d+H)?(?:\d+M)?(?:\d+S)?)?$/;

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

// ---------------------------------------------------------------------------
// Editor especializado de "Valor" según tipo_dato
// ---------------------------------------------------------------------------

const VALOR_HELP_POR_TIPO = {
    string: "Texto libre.",
    int: "Solo dígitos. Acepta signo negativo al inicio.",
    bool: "Sí = verdadero, No = falso.",
    json: "Objeto o arreglo JSON. Se valida al salir del campo.",
    duration: "Formato ISO 8601: PT1H30M, P30D, P1Y6M.",
};

function setValorBoolUI(esTrue) {
    // El switch on/off se refleja como `checked`. La label cambia a Sí/No.
    // Asignamos property y attribute para cubrir el caso en que el componente
    // todavía no se inicializa (attribute es el seed inicial del WC).
    if (esTrue) {
        panelValorBool.checked = true;
        panelValorBool.setAttribute("checked", "");
        panelValorBoolLabel.textContent = "Sí";
    } else {
        panelValorBool.checked = false;
        panelValorBool.removeAttribute("checked");
        panelValorBoolLabel.textContent = "No";
    }
}

function getValorBoolPayload() {
    // Lee property si está disponible, attribute como fallback.
    const propChecked = panelValorBool && panelValorBool.checked;
    const attrChecked = panelValorBool && panelValorBool.hasAttribute("checked");
    const checked = propChecked === true || (propChecked === undefined && attrChecked);
    return checked ? "true" : "false";
}

function aplicarEditorPorTipo(tipo, valorInicial = "") {
    // Oculta los 3 editores y muestra solo el que corresponde al tipo.
    panelValor.hidden = true;
    panelValorInput.hidden = true;
    panelValorBoolWrap.hidden = true;

    panelValorHelp.textContent = VALOR_HELP_POR_TIPO[tipo] || "";

    if (tipo === "string") {
        panelValor.hidden = false;
        panelValor.placeholder = "Texto del parámetro";
        panelValor.value = valorInicial || "";
    } else if (tipo === "json") {
        panelValor.hidden = false;
        panelValor.placeholder = '{"clave": "valor"} o [1, 2, 3]';
        panelValor.value = valorInicial || "";
    } else if (tipo === "int") {
        panelValorInput.hidden = false;
        panelValorInput.placeholder = "Ej. 10, -5, 1000";
        panelValorInput.setAttribute("inputmode", "numeric");
        panelValorInput.setAttribute("pattern", "-?[0-9]+");
        panelValorInput.value = valorInicial || "";
    } else if (tipo === "duration") {
        panelValorInput.hidden = false;
        panelValorInput.placeholder = "PT1H30M, P30D, P1Y6M";
        panelValorInput.removeAttribute("inputmode");
        panelValorInput.removeAttribute("pattern");
        panelValorInput.value = valorInicial || "";
    } else if (tipo === "bool") {
        panelValorBoolWrap.hidden = false;
        const esTrue = valorInicial === "true";
        setValorBoolUI(esTrue);
    }

    panelSetFieldError("valor", "");
}

function leerValorSegunTipo(tipo) {
    if (tipo === "string" || tipo === "json") return panelValor.value;
    if (tipo === "int" || tipo === "duration") return panelValorInput.value.trim();
    if (tipo === "bool") return getValorBoolPayload();
    return "";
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
                { name: "descripcion", dataType: "string" },
                { name: "valor", dataType: "string" },
                { name: "tipo_dato", dataType: "string" },
                { name: "categoria", dataType: "string" },
                { name: "activo", dataType: "boolean" },
            ],
        });
    } catch (e) {
        console.error("Error cargando parámetros:", e);
        actualizarContador(0);
    }
}

// ---------------------------------------------------------------------------
// Slide panel
// ---------------------------------------------------------------------------

function panelSetFieldError(field, message) {
    const errorEl = document.getElementById(`pa-panel-${field}-error`);
    const inputEl = document.getElementById(`pa-panel-${field}`);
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
    panelSetFieldError("descripcion", "");
    panelSetFieldError("valor", "");
    panelSetFieldError("tipo_dato", "");
    panelSetFieldError("categoria", "");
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
    const fields = ["clave", "nombre", "descripcion", "valor", "tipo_dato", "categoria"];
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
            panelDescripcion.value = "";
            panelTipoDato.value = "string";
            aplicarEditorPorTipo("string", "");
            panelCategoria.value = "";
            panelActivo.checked = false;
            panel.setAttribute("data-loading", "true");
            if (panelDelete) panelDelete.hidden = true;
        } else {
            panelSubtitle.textContent = registro.nombre || registro.clave || "";
            panelClave.value = registro.clave || "";
            panelNombre.value = registro.nombre || "";
            panelDescripcion.value = registro.descripcion || "";
            const tipo = registro.tipo_dato || "string";
            panelTipoDato.value = tipo;
            aplicarEditorPorTipo(tipo, registro.valor || "");
            panelCategoria.value = registro.categoria || "";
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
        panelDescripcion.value = "";
        panelTipoDato.value = "string";
        aplicarEditorPorTipo("string", "");
        panelCategoria.value = "";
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
    panelClave.value = panelClave.value.toUpperCase().replace(/\s+/g, "_");
    if (panelClave.value.length >= 3) panelSetFieldError("clave", "");
});
panelNombre.addEventListener("input", () => {
    if (panelNombre.value.trim().length > 0) panelSetFieldError("nombre", "");
});
panelCategoria.addEventListener("input", () => {
    panelCategoria.value = panelCategoria.value.toLowerCase().replace(/\s+/g, "_");
});

// Cambio de tipo de dato: reemplaza el editor de Valor y LIMPIA el campo
// (decisión confirmada: no se preserva el valor previo entre tipos).
panelTipoDato.addEventListener("change", () => {
    aplicarEditorPorTipo(panelTipoDato.value, "");
});

// Editor "int": filtra a solo dígitos + signo `-` opcional al inicio.
panelValorInput.addEventListener("input", () => {
    if (panelTipoDato.value !== "int") return;
    const v = panelValorInput.value;
    const limpio = v.replace(/[^\d-]/g, "").replace(/(?!^)-/g, "");
    if (limpio !== v) panelValorInput.value = limpio;
    if (limpio) panelSetFieldError("valor", "");
});

// Editor "duration": valida en blur con la misma regex del backend.
// Editor "json": valida JSON.parse en blur.
panelValor.addEventListener("blur", () => {
    if (panelTipoDato.value !== "json") return;
    const v = panelValor.value;
    if (!v) {
        panelSetFieldError("valor", "");
        return;
    }
    try {
        JSON.parse(v);
        panelSetFieldError("valor", "");
    } catch (_e) {
        panelSetFieldError("valor", "El valor debe ser JSON válido.");
    }
});
panelValor.addEventListener("input", () => {
    // Limpia error de JSON al editar.
    if (panelTipoDato.value === "json") panelSetFieldError("valor", "");
});

panelValorInput.addEventListener("blur", () => {
    if (panelTipoDato.value !== "duration") return;
    const v = panelValorInput.value.trim();
    if (!v) {
        panelSetFieldError("valor", "");
        return;
    }
    if (!ISO_DURATION_RE.test(v) || v === "P") {
        panelSetFieldError(
            "valor",
            "El valor debe ser una duración ISO 8601, ej. PT1H30M, P30D, P1Y6M."
        );
    } else {
        panelSetFieldError("valor", "");
    }
});

// Toggle bool: la label Sí/No se actualiza al click del smart-switch-button.
// El bundle Smart.UI dispara `change` con detail.value.
panelValorBool.addEventListener("change", (e) => {
    const checked = e.detail && typeof e.detail.value === "boolean"
        ? e.detail.value
        : panelValorBool.checked === true;
    panelValorBoolLabel.textContent = checked ? "Sí" : "No";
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

    const clave = panelClave.value.trim().toUpperCase().replace(/\s+/g, "_");
    const nombre = panelNombre.value.trim();
    const descripcion = panelDescripcion.value;
    const tipoDato = panelTipoDato.value;
    const valor = leerValorSegunTipo(tipoDato);
    const categoria = (panelCategoria.value || "general").trim().toLowerCase();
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
    // Validación cliente por tipo (blank siempre se permite).
    if (valor !== "") {
        if (tipoDato === "int" && !/^-?\d+$/.test(valor)) {
            panelSetFieldError("valor", "El valor debe ser un número entero.");
            valido = false;
        } else if (tipoDato === "json") {
            try {
                JSON.parse(valor);
            } catch (_e) {
                panelSetFieldError("valor", "El valor debe ser JSON válido.");
                valido = false;
            }
        } else if (tipoDato === "duration" && (!ISO_DURATION_RE.test(valor) || valor === "P")) {
            panelSetFieldError(
                "valor",
                "El valor debe ser una duración ISO 8601, ej. PT1H30M, P30D, P1Y6M."
            );
            valido = false;
        }
    }
    if (!valido) return;

    panelSubmit.disabled = true;
    const textoOriginal = panelSubmit.textContent;
    panelSubmit.textContent = "Guardando...";

    try {
        const payload = {
            clave,
            nombre,
            descripcion,
            tipo_dato: tipoDato,
            valor,
            categoria,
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
    gridRef = document.getElementById("pa-grid");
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
            width: "16%",
            cellsAlign: "left",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
        },
        {
            label: "Nombre",
            dataField: "nombre",
            width: "24%",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
        },
        {
            label: "Valor",
            dataField: "valor",
            width: "22%",
            allowEdit: false,
            allowFilter: false,
            formatFunction: (settings) => {
                const v = settings.value ?? "";
                const display = String(v).length > 60 ? String(v).slice(0, 57) + "…" : String(v);
                settings.value = display;
                settings.template = `<span title="${escapeHtml(v)}">${escapeHtml(display)}</span>`;
            },
        },
        {
            label: "Tipo",
            dataField: "tipo_dato",
            width: "10%",
            allowEdit: false,
            allowFilter: false,
            formatFunction: (settings) => {
                const label = TIPO_DATO_LABELS[settings.value] || settings.value || "—";
                settings.value = label;
                settings.template = label;
            },
        },
        {
            label: "Categoría",
            dataField: "categoria",
            width: "12%",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
        },
        {
            label: "Activo",
            dataField: "activo",
            width: "8%",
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
