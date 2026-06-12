/* Dashboard del módulo Seguridad — épica 1.24
 * Hace 1 sólo GET al endpoint agregado y pinta KPIs, charts y listas.
 * Sin polling: el botón "Actualizar" del header refresca a demanda.
 */
import { apiGet, ApiError } from "../../api.js";

const API_URL = "/api/seguridad/dashboard-seguridad/resumen/";

// Paleta para el donut por TipoUsuario. Mapeo color semántico (campo
// TipoUsuario.color) -> token OOS. Usado para el sw del donut y la línea.
const COLOR_MAP = {
    danger:  "var(--status-danger)",
    warning: "var(--status-warning)",
    success: "var(--status-active)",
    info:    "var(--status-info)",
    neutral: "var(--status-inactive)",
};

const NF_ES = new Intl.NumberFormat("es-MX");

const root = document.querySelector(".dash-seg");
const refreshBtn = document.getElementById("dashSegRefresh");
const retryBtn = document.getElementById("dashSegRetry");
const errorEl = document.getElementById("dashSegError");
const errorMsgEl = document.getElementById("dashSegErrorMsg");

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

function iniciales(nombreCompleto) {
    if (!nombreCompleto) return "?";
    const partes = nombreCompleto.trim().split(/\s+/);
    if (partes.length === 1) return partes[0].slice(0, 1).toUpperCase();
    return (partes[0][0] + partes[1][0]).toUpperCase();
}

function colorDeTipo(claveColor) {
    return COLOR_MAP[claveColor] || COLOR_MAP.neutral;
}

function setLoading(state) {
    root.dataset.loading = state ? "true" : "false";
    refreshBtn.disabled = !!state;
}

function showError(message) {
    errorMsgEl.textContent = message;
    errorEl.hidden = false;
}

function hideError() {
    errorEl.hidden = true;
}

// ---------------------------------------------------------------------------
// Renderizado de KPIs
// ---------------------------------------------------------------------------

const KPI_DELTA_ICONS = {
    up:    '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 19V5M5 12l7-7 7 7"/></svg>',
    down:  '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 5v14M19 12l-7 7-7-7"/></svg>',
    alert: '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3 2 21h20L12 3Z"/><path d="M12 10v5M12 18v.5"/></svg>',
    flat:  "",
};

function renderKpis(kpis) {
    for (const [key, payload] of Object.entries(kpis)) {
        const card = root.querySelector(`[data-kpi="${key}"]`);
        if (!card) continue;
        const valueEl = card.querySelector("[data-kpi-value]");
        const deltaEl = card.querySelector("[data-kpi-delta]");
        const valor = typeof payload.valor === "number"
            ? NF_ES.format(payload.valor)
            : payload.valor;
        valueEl.textContent = valor;
        deltaEl.className = `stat__delta stat__delta--${payload.delta_dir || "flat"}`;
        deltaEl.innerHTML = `${KPI_DELTA_ICONS[payload.delta_dir] || ""}<span>${escapeHtml(payload.delta_label || "")}</span>`;
    }
}

// ---------------------------------------------------------------------------
// Chart 7 días (SVG inline, sin libs externas)
// ---------------------------------------------------------------------------

function renderChart7d(buckets) {
    const container = document.getElementById("dashSegChart7d");
    const sub = document.getElementById("dashSegChartSub");
    const totalOk = buckets.reduce((a, d) => a + d.exitosos, 0);
    const totalFail = buckets.reduce((a, d) => a + d.fallidos, 0);
    sub.innerHTML = `${NF_ES.format(totalOk)} accesos exitosos · ${NF_ES.format(totalFail)} fallidos`;

    if (buckets.length === 0 || totalOk + totalFail === 0) {
        container.innerHTML = '<div class="dash-list__empty">No hay actividad de login registrada en los últimos 7 días.</div>';
        return;
    }

    const w = 720, h = 240;
    const padL = 44, padR = 16, padT = 16, padB = 32;
    const innerW = w - padL - padR;
    const innerH = h - padT - padB;
    const maxV = Math.max(...buckets.map(d => d.exitosos), 1);
    const stepX = buckets.length > 1 ? innerW / (buckets.length - 1) : 0;
    const pts = buckets.map((d, i) => [
        padL + i * stepX,
        padT + innerH - (d.exitosos / maxV) * innerH,
    ]);
    const linePath = "M" + pts.map(p => p.join(",")).join(" L");
    const areaPath = `${linePath} L${padL + innerW},${padT + innerH} L${padL},${padT + innerH} Z`;
    const ticks = [0, 0.25, 0.5, 0.75, 1].map(p => Math.round(maxV * (1 - p)));

    const gridLines = [0, 0.25, 0.5, 0.75, 1]
        .map(p => `<line x1="${padL}" x2="${padL + innerW}" y1="${padT + innerH * p}" y2="${padT + innerH * p}" />`)
        .join("");
    const yLabels = ticks
        .map((v, i) => `<text x="${padL - 8}" y="${padT + innerH * (i * 0.25) + 4}" class="chart-axis-label" text-anchor="end">${NF_ES.format(v)}</text>`)
        .join("");
    const xLabels = buckets
        .map((d, i) => `<text x="${padL + i * stepX}" y="${h - 8}" class="chart-axis-label" text-anchor="middle">${escapeHtml(d.dia)}</text>`)
        .join("");
    const dots = pts
        .map((p, i) => {
            const d = buckets[i];
            const tooltip = `${d.dia} · ${NF_ES.format(d.exitosos)} exitosos · ${NF_ES.format(d.fallidos)} fallidos`;
            return `<g><circle cx="${p[0]}" cy="${p[1]}" r="3.5" fill="var(--bg-elevated)" stroke="var(--oos-primary)" stroke-width="2"><title>${escapeHtml(tooltip)}</title></circle></g>`;
        })
        .join("");

    container.innerHTML = `
        <svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">
            <defs>
                <linearGradient id="dash-seg-chart-grad" x1="0" x2="0" y1="0" y2="1">
                    <stop offset="0%" stop-color="var(--oos-primary)" stop-opacity="0.18"/>
                    <stop offset="100%" stop-color="var(--oos-primary)" stop-opacity="0"/>
                </linearGradient>
            </defs>
            <g class="chart-grid">${gridLines}</g>
            ${yLabels}
            <path d="${areaPath}" fill="url(#dash-seg-chart-grad)"/>
            <path d="${linePath}" class="chart-line"/>
            ${dots}
            ${xLabels}
        </svg>
    `;
}

// ---------------------------------------------------------------------------
// Donut por tipo de usuario
// ---------------------------------------------------------------------------

function renderDonut(segments) {
    const wrap = document.getElementById("dashSegDonut");
    if (!segments || segments.length === 0) {
        wrap.innerHTML = '<div class="dash-list__empty">Sin usuarios activos con tipo asignado.</div>';
        return;
    }
    const total = segments.reduce((a, s) => a + s.count, 0);
    if (total === 0) {
        wrap.innerHTML = '<div class="dash-list__empty">Sin usuarios activos.</div>';
        return;
    }

    const r = 60, cx = 80, cy = 80, c = 2 * Math.PI * r;
    let offset = 0;
    const arcs = segments
        .map(s => {
            const frac = s.count / total;
            const dash = frac * c;
            const arc = `<circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="${colorDeTipo(s.color)}" stroke-width="18" stroke-dasharray="${dash} ${c - dash}" stroke-dashoffset="${-offset}" transform="rotate(-90 ${cx} ${cy})" stroke-linecap="butt"><title>${escapeHtml(s.nombre)}: ${NF_ES.format(s.count)} (${Math.round(frac * 100)}%)</title></circle>`;
            offset += dash;
            return arc;
        })
        .join("");

    const legendRows = segments
        .map(s => {
            const pct = Math.round((s.count / total) * 100);
            return `
                <div class="donut-legend__row">
                    <span class="donut-legend__sw" style="background: ${colorDeTipo(s.color)};"></span>
                    <span class="donut-legend__label">${escapeHtml(s.nombre)}</span>
                    <span class="donut-legend__val">${NF_ES.format(s.count)}</span>
                    <span class="donut-legend__pct">${pct}%</span>
                </div>
            `;
        })
        .join("");

    wrap.innerHTML = `
        <svg viewBox="0 0 160 160" class="donut">
            <circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="var(--bg-subtle)" stroke-width="18"/>
            ${arcs}
            <text x="${cx}" y="${cy - 2}" text-anchor="middle" style="font-size: 22px; font-weight: 600; fill: var(--fg-strong);" font-variant-numeric="tabular-nums">${NF_ES.format(total)}</text>
            <text x="${cx}" y="${cy + 16}" text-anchor="middle" style="font-size: 10px; fill: var(--fg-muted); letter-spacing: 0.5px; text-transform: uppercase;">Usuarios</text>
        </svg>
        <div class="donut-legend">${legendRows}</div>
    `;
}

// ---------------------------------------------------------------------------
// Listas
// ---------------------------------------------------------------------------

function renderPendientes(pendientes) {
    const list = document.getElementById("dashSegPendientes");
    const sub = document.getElementById("dashSegPendientesSub");
    sub.innerHTML = pendientes.length
        ? `${pendientes.length} ${pendientes.length === 1 ? "usuario sin activar su cuenta" : "usuarios sin activar su cuenta"}`
        : "No hay usuarios pendientes de activación";

    if (pendientes.length === 0) {
        list.innerHTML = '<div class="dash-list__empty">No hay usuarios pendientes de activación.</div>';
        return;
    }
    list.innerHTML = pendientes
        .map(u => `
            <div class="dash-list__row">
                <span class="dash-list__avatar" aria-hidden="true">${escapeHtml(iniciales(u.nombre_completo))}</span>
                <div style="flex: 1; min-width: 0;">
                    <div class="dash-list__name">${escapeHtml(u.nombre_completo)}</div>
                    <div class="dash-list__meta dash-list__meta--mono">${escapeHtml(u.email || u.username)}</div>
                </div>
                <div class="dash-list__right">
                    <span class="dash-list__time">${escapeHtml(u.hace)}</span>
                    ${u.expira_pronto ? '<span class="pill pill--pending">Expira pronto</span>' : ""}
                </div>
            </div>
        `)
        .join("");
}

function renderSospechosos(sospechosos) {
    const list = document.getElementById("dashSegSospechosos");
    if (sospechosos.length === 0) {
        list.innerHTML = '<div class="dash-list__empty">Sin intentos sospechosos en las últimas 24 h.</div>';
        return;
    }
    list.innerHTML = sospechosos
        .map(s => {
            const usuarioHtml = s.username
                ? `<span class="dash-list__meta--mono">${escapeHtml(s.username)}</span>`
                : '<span class="u-text-mute">Usuario desconocido</span>';
            return `
                <div class="dash-list__row">
                    <span class="dash-suspicious__icon" aria-hidden="true">
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3 2 21h20L12 3Z"/><path d="M12 10v5M12 18v.5"/></svg>
                    </span>
                    <div style="flex: 1; min-width: 0;">
                        <div class="dash-list__name">
                            ${usuarioHtml}
                            <span class="dash-suspicious__meta"> · </span>
                            <span class="dash-suspicious__meta dash-list__meta--mono">${escapeHtml(s.ip)}</span>
                        </div>
                        <div class="dash-list__meta">
                            ${escapeHtml(s.motivo)} · <strong>${NF_ES.format(s.intentos)} intentos</strong>
                        </div>
                    </div>
                    <span class="dash-list__time">${escapeHtml(s.hora_local)}</span>
                </div>
            `;
        })
        .join("");
}

function renderBitacora(eventos) {
    const list = document.getElementById("dashSegBitacora");
    if (eventos.length === 0) {
        list.innerHTML = '<div class="dash-list__empty">Sin acciones registradas recientemente.</div>';
        return;
    }
    list.innerHTML = eventos
        .map(e => `
            <div class="dash-list__row">
                <span class="dash-audit__dot dash-audit__dot--${escapeHtml(e.severity)}" aria-hidden="true"></span>
                <span class="dash-list__time" style="width: 52px; flex-shrink: 0;">${escapeHtml(e.hora_local)}</span>
                <div style="flex: 1; min-width: 0;">
                    <span class="dash-audit__actor">${escapeHtml(e.actor)}</span>
                    <span class="u-text-mute"> ${escapeHtml(e.accion_legible)} </span>
                    <span class="dash-audit__target">${escapeHtml(e.target)}</span>
                </div>
            </div>
        `)
        .join("");
}

// ---------------------------------------------------------------------------
// Orquestador
// ---------------------------------------------------------------------------

async function loadDashboard() {
    setLoading(true);
    hideError();
    try {
        const data = await apiGet(API_URL);
        renderKpis(data.kpis);
        renderChart7d(data.logins_7d);
        renderDonut(data.distribucion_tipo_usuario);
        renderPendientes(data.pendientes_activacion);
        renderSospechosos(data.intentos_sospechosos_24h);
        renderBitacora(data.bitacora_reciente);
    } catch (err) {
        const msg = err instanceof ApiError
            ? `No se pudo cargar el dashboard (${err.status}).`
            : "No se pudo cargar el dashboard. Revisa tu conexión.";
        showError(msg);
        console.error("[dashboard_seguridad] load error", err);
    } finally {
        setLoading(false);
    }
}

refreshBtn.addEventListener("click", loadDashboard);
retryBtn.addEventListener("click", loadDashboard);

loadDashboard();
