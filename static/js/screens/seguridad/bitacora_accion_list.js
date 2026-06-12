import { apiGet } from "../../api.js";

const API_URL = "/api/seguridad/bitacora-accion/";
const PAGE_SIZE = 50000;

// Refs del DOM
const fechaDesdeEl = document.getElementById("bn-fecha-desde");
const fechaHastaEl = document.getElementById("bn-fecha-hasta");
const accionEl = document.getElementById("bn-accion");
const limpiarBtn = document.getElementById("bn-limpiar");
const refreshBtn = document.getElementById("bn-refresh");
const exportBtn = document.getElementById("bn-export");
const counterEl = document.getElementById("bn-counter");
const limiteEl = document.getElementById("bn-limite");

// Refs del slide panel
const panel = document.getElementById("bn-panel");
const panelBackdrop = document.getElementById("bn-panel-backdrop");
const panelTitle = document.getElementById("bn-panel-title");
const panelSubtitle = document.getElementById("bn-panel-subtitle");
const panelSkeleton = document.getElementById("bn-panel-skeleton");
const panelContent = document.getElementById("bn-panel-content");
const panelClose = document.getElementById("bn-panel-close");

let gridRef = null;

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

function actualizarContador(n, capado) {
    counterEl.textContent = new Intl.NumberFormat("es-MX").format(n);
    limiteEl.hidden = !capado;
}

function fechaIsoLocal(date) {
    const y = date.getFullYear();
    const m = String(date.getMonth() + 1).padStart(2, "0");
    const d = String(date.getDate()).padStart(2, "0");
    return `${y}-${m}-${d}`;
}

function setRangoDefault() {
    const hoy = new Date();
    const desde = new Date(hoy.getFullYear(), hoy.getMonth(), 1);
    fechaDesdeEl.value = fechaIsoLocal(desde);
    fechaHastaEl.value = fechaIsoLocal(hoy);
}

function paramsActuales() {
    const params = new URLSearchParams();
    if (fechaDesdeEl.value) {
        params.set("fecha_hora__gte", `${fechaDesdeEl.value}T00:00:00`);
    }
    if (fechaHastaEl.value) {
        params.set("fecha_hora__lte", `${fechaHastaEl.value}T23:59:59`);
    }
    if (accionEl.value) params.set("accion", accionEl.value);
    params.set("ordering", "-fecha_hora");
    params.set("page_size", String(PAGE_SIZE));
    return params;
}

function formatearFechaHora(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return new Intl.DateTimeFormat("es-MX", {
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hour12: false,
    }).format(d);
}

// ---------------------------------------------------------------------------
// Carga de datos
// ---------------------------------------------------------------------------

async function cargar() {
    const params = paramsActuales();
    let data;
    try {
        data = await apiGet(`${API_URL}?${params.toString()}`);
    } catch (e) {
        actualizarContador(0, false);
        alert(`No se pudieron cargar las acciones: ${e.message}`);
        return;
    }
    const items = data.results || [];
    items.forEach((it) => {
        it.fecha_hora_fmt = formatearFechaHora(it.fecha_hora);
    });
    const total = typeof data.count === "number" ? data.count : items.length;
    const capado = total > items.length;
    actualizarContador(items.length, capado);

    if (gridRef) {
        // Limpia filtros de columna antes de reemplazar el dataSource para
        // evitar que el grid mantenga filtros aplicados sobre datos nuevos.
        try { gridRef.clearFilter?.(); } catch { /* ignore */ }
        gridRef.dataSource = new window.Smart.DataAdapter({
            dataSource: items,
            dataFields: [
                { name: "id", dataType: "number" },
                { name: "fecha_hora", dataType: "string" },
                { name: "fecha_hora_fmt", dataType: "string" },
                { name: "usuario_username", dataType: "string" },
                { name: "usuario_nombre", dataType: "string" },
                { name: "programa_clave", dataType: "string" },
                { name: "programa_nombre", dataType: "string" },
                { name: "accion", dataType: "string" },
                { name: "accion_display", dataType: "string" },
                { name: "tabla_afectada", dataType: "string" },
                { name: "registro_id", dataType: "number" },
                { name: "descripcion", dataType: "string" },
                { name: "ip", dataType: "string" },
            ],
        });
        try { gridRef.refresh?.(); } catch { /* ignore */ }
    }
}

// ---------------------------------------------------------------------------
// Grid
// ---------------------------------------------------------------------------

const ACCION_BADGE_CLASS = {
    CREATE: "tipo-badge--success",
    UPDATE: "tipo-badge--info",
    DELETE: "tipo-badge--danger",
    EXPORT: "tipo-badge--neutral",
    PRINT: "tipo-badge--neutral",
    READ: "tipo-badge--neutral",
    LOGIN_BUSINESS: "tipo-badge--info",
    AUTORIZAR: "tipo-badge--warning",
    EJECUTAR: "tipo-badge--neutral",
    REENVIAR_LINK: "tipo-badge--neutral",
    INACTIVAR: "tipo-badge--danger",
    REACTIVAR: "tipo-badge--success",
    RESETEAR_2FA: "tipo-badge--warning",
    CANCELAR_INVITACION: "tipo-badge--danger",
    RESTABLECER_PWD: "tipo-badge--warning",
};

async function initGrid() {
    await customElements.whenDefined("smart-grid");
    gridRef = document.getElementById("bn-grid");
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
    gridRef.selection = { enabled: false };
    gridRef.sorting = { enabled: true, mode: "one" };
    gridRef.filtering = {
        enabled: true,
        filterRow: { visible: true, menu: false, applyMode: "auto" },
        filterMenu: { visible: false },
    };
    gridRef.editing = { enabled: false };
    gridRef.behavior = { columnResizeMode: "growAndShrink" };
    gridRef.paging = { enabled: false };
    gridRef.pager = { visible: false };

    gridRef.columns = [
        {
            label: "Fecha y hora",
            dataField: "fecha_hora_fmt",
            width: "15%",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
            formatFunction: (s) => {
                s.template = `<span class="u-mono">${escapeHtml(s.value || "")}</span>`;
            },
        },
        {
            label: "Usuario",
            dataField: "usuario_username",
            width: "11%",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
            formatFunction: (s) => {
                const row = s.row && s.row.data ? s.row.data : {};
                const username = row.usuario_username || "";
                const nombre = row.usuario_nombre || "";
                if (username) {
                    s.template =
                        `<div><strong>${escapeHtml(username)}</strong>` +
                        (nombre && nombre !== username
                            ? `<div class="u-text-mute u-text-xs">${escapeHtml(nombre)}</div>`
                            : "") +
                        `</div>`;
                } else {
                    s.template = `<span class="u-text-mute">—</span>`;
                }
            },
        },
        {
            label: "Acción",
            dataField: "accion_display",
            width: "11%",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
            formatFunction: (s) => {
                const row = s.row && s.row.data ? s.row.data : {};
                const cls = ACCION_BADGE_CLASS[row.accion] || "tipo-badge--neutral";
                s.template = `<span class="tipo-badge ${cls}">${escapeHtml(s.value || "")}</span>`;
            },
        },
        {
            label: "Programa",
            dataField: "programa_nombre",
            width: "14%",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
            formatFunction: (s) => {
                const row = s.row && s.row.data ? s.row.data : {};
                s.template =
                    `<div>${escapeHtml(row.programa_nombre || "")}` +
                    `<div class="u-mono u-text-xs u-text-mute">${escapeHtml(row.programa_clave || "")}</div>` +
                    `</div>`;
            },
        },
        {
            label: "Tabla afectada",
            dataField: "tabla_afectada",
            width: "14%",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
            formatFunction: (s) => {
                s.template = s.value
                    ? `<span class="u-mono">${escapeHtml(s.value)}</span>`
                    : `<span class="u-text-mute">—</span>`;
            },
        },
        {
            label: "Registro",
            dataField: "registro_id",
            width: "8%",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
            cellsAlign: "right",
            formatFunction: (s) => {
                s.template =
                    s.value === null || s.value === undefined
                        ? `<span class="u-text-mute">—</span>`
                        : `<span class="u-mono">${escapeHtml(s.value)}</span>`;
            },
        },
        {
            label: "IP",
            dataField: "ip",
            width: "9%",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
            formatFunction: (s) => {
                s.template = s.value
                    ? `<span class="u-mono">${escapeHtml(s.value)}</span>`
                    : `<span class="u-text-mute">—</span>`;
            },
        },
        {
            label: "Descripción",
            dataField: "descripcion",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
            formatFunction: (s) => {
                s.template = s.value ? escapeHtml(s.value) : `<span class="u-text-mute">—</span>`;
            },
        },
    ];

    // Click sobre una fila -> abre el slideover con el detalle.
    gridRef.addEventListener("rowClick", (e) => {
        const id = e.detail?.row?.data?.id;
        if (id) abrirDetalle(id);
    });
}

// ---------------------------------------------------------------------------
// Slide panel: detalle + diff
// ---------------------------------------------------------------------------

function setPanelOpen(open) {
    if (open) {
        panelBackdrop.hidden = false;
        panel.hidden = false;
        requestAnimationFrame(() => {
            panel.setAttribute("data-open", "true");
            panelBackdrop.setAttribute("data-open", "true");
        });
    } else {
        panel.removeAttribute("data-open");
        panelBackdrop.removeAttribute("data-open");
        setTimeout(() => {
            panel.hidden = true;
            panelBackdrop.hidden = true;
        }, 200);
    }
}

function renderDiff(accion, antes, despues) {
    const body = document.getElementById("bn-d-diff-body");
    const section = document.getElementById("bn-d-diff");

    // Acciones que no tienen datos antes/después relevantes
    const SIN_DIFF = new Set(["EXPORT", "PRINT", "READ", "AUTORIZAR", "EJECUTAR", "LOGIN_BUSINESS"]);
    if (SIN_DIFF.has(accion) || (!antes && !despues)) {
        section.hidden = true;
        body.innerHTML = "";
        return;
    }
    section.hidden = false;

    const a = antes || {};
    const d = despues || {};
    const keys = Array.from(new Set([...Object.keys(a), ...Object.keys(d)])).sort();

    if (!keys.length) {
        body.innerHTML = `<div class="diff-empty">Sin datos para comparar.</div>`;
        return;
    }

    const fmt = (v) => {
        if (v === null || v === undefined) return "";
        if (typeof v === "object") return JSON.stringify(v);
        return String(v);
    };

    const header = `<div class="diff-section__header"><div>Campo</div><div>Antes</div><div>Después</div></div>`;
    const rows = keys
        .map((k) => {
            const va = fmt(a[k]);
            const vd = fmt(d[k]);
            const cambio = JSON.stringify(a[k]) !== JSON.stringify(d[k]);
            const claseRow = cambio ? "diff-row diff-row--changed" : "diff-row";
            const celdaAntes = va
                ? `<div class="diff-row__cell diff-row__cell--antes">${escapeHtml(va)}</div>`
                : `<div class="diff-row__cell diff-row__cell--empty">—</div>`;
            const celdaDespues = vd
                ? `<div class="diff-row__cell diff-row__cell--despues">${escapeHtml(vd)}</div>`
                : `<div class="diff-row__cell diff-row__cell--empty">—</div>`;
            return (
                `<div class="${claseRow}">` +
                `<div class="diff-row__key">${escapeHtml(k)}</div>` +
                celdaAntes +
                celdaDespues +
                `</div>`
            );
        })
        .join("");

    body.innerHTML = header + rows;
}

async function abrirDetalle(id) {
    setPanelOpen(true);
    panelSubtitle.textContent = "";
    panelSkeleton.hidden = false;
    panelContent.hidden = true;

    let detalle;
    try {
        detalle = await apiGet(`${API_URL}${id}/`);
    } catch (e) {
        panelSkeleton.hidden = true;
        panelContent.hidden = true;
        alert(`No se pudo cargar el detalle: ${e.message}`);
        return;
    }

    panelTitle.textContent = `${detalle.accion_display || detalle.accion} · ${detalle.programa_nombre || detalle.programa_clave || "—"}`;
    panelSubtitle.textContent = formatearFechaHora(detalle.fecha_hora);

    document.getElementById("bn-d-fecha").textContent = formatearFechaHora(detalle.fecha_hora);
    document.getElementById("bn-d-usuario").textContent =
        detalle.usuario_username +
        (detalle.usuario_nombre && detalle.usuario_nombre !== detalle.usuario_username
            ? ` — ${detalle.usuario_nombre}`
            : "");
    document.getElementById("bn-d-accion").textContent = detalle.accion_display || detalle.accion;
    document.getElementById("bn-d-programa").textContent =
        `${detalle.programa_nombre || ""}${detalle.programa_clave ? ` (${detalle.programa_clave})` : ""}`;
    document.getElementById("bn-d-subprograma").textContent = detalle.subprograma_clave || "—";
    document.getElementById("bn-d-privilegio").textContent = detalle.privilegio_clave || "—";
    document.getElementById("bn-d-tabla").textContent = detalle.tabla_afectada || "—";
    document.getElementById("bn-d-registro").textContent =
        detalle.registro_id !== null && detalle.registro_id !== undefined
            ? detalle.registro_id
            : "—";
    document.getElementById("bn-d-ip").textContent = detalle.ip || "—";
    document.getElementById("bn-d-session").textContent = detalle.session_key || "—";
    document.getElementById("bn-d-descripcion").textContent = detalle.descripcion || "—";

    renderDiff(detalle.accion, detalle.datos_antes, detalle.datos_despues);

    panelSkeleton.hidden = true;
    panelContent.hidden = false;
}

// ---------------------------------------------------------------------------
// Eventos
// ---------------------------------------------------------------------------

fechaDesdeEl.addEventListener("change", cargar);
fechaHastaEl.addEventListener("change", cargar);
accionEl.addEventListener("change", cargar);

limpiarBtn.addEventListener("click", () => {
    setRangoDefault();
    accionEl.value = "";
    cargar();
});

refreshBtn.addEventListener("click", cargar);

panelClose.addEventListener("click", () => setPanelOpen(false));
panelBackdrop.addEventListener("click", () => setPanelOpen(false));

if (exportBtn && !exportBtn.disabled) {
    exportBtn.addEventListener("click", () => {
        if (!gridRef) return;
        gridRef.dataExport.fileName = exportFileName(
            exportBtn.dataset.programaNombre || "Bitacora_de_accion"
        );
        try {
            gridRef.exportData("xlsx");
        } catch (err) {
            console.error("Error al exportar:", err);
            alert("No se pudo exportar.");
        }
    });
}

// ---------------------------------------------------------------------------
// Init
// ---------------------------------------------------------------------------

(async function init() {
    setRangoDefault();
    await initGrid();
    await cargar();
})();
