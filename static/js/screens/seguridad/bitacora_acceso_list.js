import { apiGet } from "../../api.js";

const API_URL = "/api/seguridad/bitacora-acceso/";
const PAGE_SIZE = 50000;

// Refs del DOM
const fechaDesdeEl = document.getElementById("ba-fecha-desde");
const fechaHastaEl = document.getElementById("ba-fecha-hasta");
const tipoEl = document.getElementById("ba-tipo");
const limpiarBtn = document.getElementById("ba-limpiar");
const refreshBtn = document.getElementById("ba-refresh");
const exportBtn = document.getElementById("ba-export");
const counterEl = document.getElementById("ba-counter");
const limiteEl = document.getElementById("ba-limite");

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
    // Desde = primer día del mes actual; Hasta = hoy.
    const desde = new Date(hoy.getFullYear(), hoy.getMonth(), 1);
    fechaDesdeEl.value = fechaIsoLocal(desde);
    fechaHastaEl.value = fechaIsoLocal(hoy);
}

function paramsActuales() {
    const params = new URLSearchParams();
    if (fechaDesdeEl.value) {
        // gte inicio del día
        params.set("fecha_hora__gte", `${fechaDesdeEl.value}T00:00:00`);
    }
    if (fechaHastaEl.value) {
        // lte fin del día
        params.set("fecha_hora__lte", `${fechaHastaEl.value}T23:59:59`);
    }
    if (tipoEl.value) {
        params.set("tipo", tipoEl.value);
    }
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
        alert(`No se pudieron cargar los eventos: ${e.message}`);
        return;
    }
    const items = data.results || [];
    // Pre-formateamos la fecha para que se vea bonita en pantalla y en el
    // Excel exportado (Smart.UI Grid no soporta cellFormatFunction).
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
                { name: "tipo", dataType: "string" },
                { name: "tipo_display", dataType: "string" },
                { name: "usuario_username", dataType: "string" },
                { name: "usuario_nombre", dataType: "string" },
                { name: "username_intentado", dataType: "string" },
                { name: "ip", dataType: "string" },
                { name: "session_key", dataType: "string" },
                { name: "motivo", dataType: "string" },
            ],
        });
    }
}

// ---------------------------------------------------------------------------
// Grid
// ---------------------------------------------------------------------------

const TIPO_BADGE_CLASS = {
    LOGIN_OK: "tipo-badge--success",
    LOGIN_FALLIDO: "tipo-badge--danger",
    LOGOUT: "tipo-badge--neutral",
    SESION_EXPIRADA: "tipo-badge--warning",
    CUENTA_BLOQUEADA: "tipo-badge--danger",
    PASSWORD_RESET: "tipo-badge--neutral",
    PASSWORD_CHANGED: "tipo-badge--neutral",
    MFA_OK: "tipo-badge--success",
    MFA_FALLIDO: "tipo-badge--danger",
};

async function initGrid() {
    await customElements.whenDefined("smart-grid");
    gridRef = document.getElementById("ba-grid");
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
            width: "16%",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
            formatFunction: (s) => {
                s.template = `<span class="u-mono">${escapeHtml(s.value || "")}</span>`;
            },
        },
        {
            label: "Tipo",
            dataField: "tipo_display",
            width: "12%",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
            formatFunction: (s) => {
                const row = s.row && s.row.data ? s.row.data : {};
                const cls = TIPO_BADGE_CLASS[row.tipo] || "tipo-badge--neutral";
                s.template = `<span class="tipo-badge ${cls}">${escapeHtml(s.value || "")}</span>`;
            },
        },
        {
            label: "Usuario",
            dataField: "usuario_username",
            width: "12%",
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
            label: "Username intentado",
            dataField: "username_intentado",
            width: "12%",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
            formatFunction: (s) => {
                s.template = `<span class="u-mono">${escapeHtml(s.value || "")}</span>`;
            },
        },
        {
            label: "IP",
            dataField: "ip",
            width: "10%",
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
            label: "Session",
            dataField: "session_key",
            width: "12%",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
            formatFunction: (s) => {
                if (!s.value) {
                    s.template = `<span class="u-text-mute">—</span>`;
                    return;
                }
                const short = String(s.value).slice(0, 8);
                s.template = `<span class="u-mono" title="${escapeHtml(s.value)}">${escapeHtml(short)}…</span>`;
            },
        },
        {
            label: "Motivo",
            dataField: "motivo",
            allowEdit: false,
            allowFilter: true,
            filterMenuMode: "basic",
            formatFunction: (s) => {
                s.template = s.value
                    ? escapeHtml(s.value)
                    : `<span class="u-text-mute">—</span>`;
            },
        },
    ];
}

// ---------------------------------------------------------------------------
// Eventos
// ---------------------------------------------------------------------------

fechaDesdeEl.addEventListener("change", cargar);
fechaHastaEl.addEventListener("change", cargar);
tipoEl.addEventListener("change", cargar);

limpiarBtn.addEventListener("click", () => {
    setRangoDefault();
    tipoEl.value = "";
    cargar();
});

refreshBtn.addEventListener("click", cargar);

if (exportBtn && !exportBtn.disabled) {
    exportBtn.addEventListener("click", () => {
        if (!gridRef) return;
        gridRef.dataExport.fileName = exportFileName(
            exportBtn.dataset.programaNombre || "Bitacora_de_acceso"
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
