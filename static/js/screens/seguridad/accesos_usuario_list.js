import { apiGet } from "../../api.js";

// ---------------------------------------------------------------------------
// Constantes y refs
// ---------------------------------------------------------------------------

const USUARIOS_API = "/api/accounts/usuarios/";
const ACCESOS_API = "/api/seguridad/accesos-usuario/";

const searchEl = document.getElementById("au-search");
const estadoEl = document.getElementById("au-estado");
const usrListEl = document.getElementById("au-usr-list");
const usrListEmptyEl = document.getElementById("au-usr-list-empty");

const emptyEl = document.getElementById("au-empty");
const detailEl = document.getElementById("au-detail");
const detailAvatarEl = document.getElementById("au-detail-avatar");
const detailNombreEl = document.getElementById("au-detail-nombre");
const detailEmailEl = document.getElementById("au-detail-email");
const detailUsernameEl = document.getElementById("au-detail-username");
const detailEstadoEl = document.getElementById("au-detail-estado");

const countRespEl = document.getElementById("au-count-resp");
const countProgEl = document.getElementById("au-count-prog");
const countPrivEl = document.getElementById("au-count-priv");
const arbolEl = document.getElementById("au-arbol");

const btnXlsx = document.getElementById("au-btn-xlsx");
const btnPdf = document.getElementById("au-btn-pdf");

const ICON_SVG = (path, size = 14) =>
    `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" ` +
    `stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${path}</svg>`;
const ICON_CHECK = ICON_SVG('<path d="M20 6 9 17l-5-5"/>', 12);
const ICON_FOLDER = ICON_SVG(
    '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z"/>',
    14,
);

const ESTADO_TO_BADGE = {
    active: { label: "Activo", cls: "badge--success" },
    pending: { label: "Pendiente", cls: "badge--warning" },
    inactive: { label: "Inactivo", cls: "badge--neutral" },
};

const ORDEN_PRIVS = [
    "CONS",
    "ALTA",
    "MOD",
    "MODIF",
    "DEL",
    "BORRAR",
    "IMP",
    "IMPRE",
    "EXP",
    "IMPORT",
    "AUTO",
    "AUTORIZAR",
];

// ---------------------------------------------------------------------------
// Estado
// ---------------------------------------------------------------------------

const state = {
    usuarios: [], // catálogo completo cargado del API (según filtro estado)
    selectedUserId: null,
    selectedData: null,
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

function initials(nombre, email) {
    const text = (nombre || email || "?").trim();
    const parts = text.split(/\s+/).filter(Boolean);
    if (parts.length === 0) return "?";
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0][0] + parts[1][0]).toUpperCase();
}

function hueFromString(s) {
    let h = 0;
    for (const ch of String(s || "")) h = (h * 31 + ch.charCodeAt(0)) % 360;
    return (h % 9) + 1;
}

function nombreCompleto(u) {
    const n = ((u.first_name || "") + " " + (u.last_name || "")).trim();
    return n || u.username || "—";
}

// ---------------------------------------------------------------------------
// Carga de usuarios
// ---------------------------------------------------------------------------

async function cargarUsuarios() {
    usrListEmptyEl.textContent = "Cargando…";
    usrListEl.innerHTML = "";
    usrListEl.appendChild(usrListEmptyEl);
    const estado = estadoEl.value;
    const qs = estado ? `?estado=${encodeURIComponent(estado)}&page_size=10000` : "?page_size=10000";
    try {
        const data = await apiGet(`${USUARIOS_API}${qs}`);
        state.usuarios = data.results || [];
        renderUsuarios();
    } catch (e) {
        console.error("Error cargando usuarios:", e);
        usrListEmptyEl.textContent = "Error al cargar los usuarios.";
    }
}

function renderUsuarios() {
    const q = (searchEl.value || "").trim().toLowerCase();
    const filtrados = q
        ? state.usuarios.filter((u) => {
              const nombre = nombreCompleto(u).toLowerCase();
              return (
                  nombre.includes(q) ||
                  (u.username || "").toLowerCase().includes(q) ||
                  (u.email || "").toLowerCase().includes(q)
              );
          })
        : state.usuarios;

    usrListEl.innerHTML = "";
    if (filtrados.length === 0) {
        const div = document.createElement("div");
        div.className = "split-pane__aside-empty";
        div.textContent = state.usuarios.length === 0 ? "No hay usuarios con ese estado." : "Sin resultados.";
        usrListEl.appendChild(div);
        return;
    }

    filtrados.forEach((u) => {
        const row = document.createElement("div");
        const isActive = u.id === state.selectedUserId;
        row.className = "row-select" + (isActive ? " is-active" : "");
        row.dataset.id = u.id;
        row.setAttribute("role", "option");
        row.setAttribute("aria-selected", isActive ? "true" : "false");
        const nombre = nombreCompleto(u);
        const email = u.email || "";
        const hue = hueFromString(u.username || nombre);
        const badge = ESTADO_TO_BADGE[u.estado];
        const badgeHtml = badge
            ? `<span class="badge ${badge.cls}" style="font-size: 10px;">${badge.label}</span>`
            : "";
        row.innerHTML =
            `<span class="avatar" data-hue="${hue}" aria-hidden="true">${escapeHtml(initials(nombre, email))}</span>` +
            `<div class="row-select__body">` +
            `<div class="row-select__title">${escapeHtml(nombre)}</div>` +
            `<div class="row-select__meta">${escapeHtml(email)}</div>` +
            `</div>` +
            `<div style="flex-shrink: 0;">${badgeHtml}</div>`;
        usrListEl.appendChild(row);
    });
}

usrListEl.addEventListener("click", (e) => {
    const row = e.target.closest(".row-select");
    if (!row) return;
    seleccionarUsuario(Number(row.dataset.id));
});

searchEl.addEventListener("input", renderUsuarios);
estadoEl.addEventListener("change", cargarUsuarios);

// ---------------------------------------------------------------------------
// Detalle del usuario seleccionado
// ---------------------------------------------------------------------------

async function seleccionarUsuario(usuarioId) {
    if (state.selectedUserId === usuarioId) return;
    state.selectedUserId = usuarioId;
    state.selectedData = null;
    renderUsuarios();
    emptyEl.hidden = true;
    detailEl.hidden = false;
    arbolEl.innerHTML = `<div style="padding: 32px; text-align: center; color: var(--fg-muted);">Cargando…</div>`;
    try {
        const data = await apiGet(`${ACCESOS_API}${usuarioId}/`);
        state.selectedData = data;
        renderDetalle();
        renderArbol();
    } catch (e) {
        console.error("Error cargando accesos:", e);
        arbolEl.innerHTML = `<div style="padding: 32px; text-align: center; color: var(--fg-muted);">No se pudieron cargar los accesos del usuario.</div>`;
    }
}

function renderDetalle() {
    const d = state.selectedData;
    if (!d) return;
    const u = d.usuario;
    detailNombreEl.textContent = u.nombre;
    detailEmailEl.textContent = u.email || "—";
    detailUsernameEl.textContent = u.username;
    detailAvatarEl.textContent = initials(u.nombre, u.email);
    detailAvatarEl.dataset.hue = hueFromString(u.username || u.nombre);

    const badge = ESTADO_TO_BADGE[u.estado];
    if (badge) {
        detailEstadoEl.textContent = badge.label;
        detailEstadoEl.className = `badge ${badge.cls}`;
    } else {
        detailEstadoEl.textContent = u.estado_display || u.estado || "—";
        detailEstadoEl.className = "badge";
    }

    countRespEl.textContent = d.counts.responsabilidades;
    countProgEl.textContent = d.counts.programas;
    countPrivEl.textContent = d.counts.privilegios;
}

// ---------------------------------------------------------------------------
// Árbol Responsabilidad → Menú → Programa × Privilegio
// ---------------------------------------------------------------------------

function renderArbol() {
    const d = state.selectedData;
    if (!d) return;
    if (d.responsabilidades.length === 0) {
        arbolEl.innerHTML = `<div style="padding: 48px 24px; text-align: center; color: var(--fg-muted);">Este usuario no tiene responsabilidades asignadas.</div>`;
        return;
    }
    arbolEl.innerHTML = d.responsabilidades.map(renderRespBlock).join("");
}

function renderRespBlock(resp) {
    const head =
        `<div class="resp-block__head">` +
        `<span class="resp-block__icon">${ICON_FOLDER}</span>` +
        `<span class="resp-block__name">${escapeHtml(resp.nombre)}</span>` +
        `<span class="resp-block__meta">${resp.counts.menus} menú${resp.counts.menus === 1 ? "" : "s"} · ${resp.counts.programas} programa${resp.counts.programas === 1 ? "" : "s"} · ${resp.counts.privilegios} privilegio${resp.counts.privilegios === 1 ? "" : "s"}</span>` +
        `</div>`;

    let cuerpo;
    if (resp.menus.length === 0) {
        cuerpo = `<div class="resp-block__empty">Sin menús configurados en esta responsabilidad.</div>`;
    } else {
        cuerpo = resp.menus.map(renderMenuBlock).join("");
    }
    return `<div class="resp-block">${head}${cuerpo}</div>`;
}

function renderMenuBlock(menu) {
    if (menu.programas.length === 0) {
        return (
            `<div class="priv-menublock">` +
            `<div class="priv-menublock__head">` +
            `<span class="priv-menublock__name">${escapeHtml(menu.etiqueta || menu.nombre)}</span>` +
            `<span class="priv-menublock__meta">sin programas</span>` +
            `</div>` +
            `</div>`
        );
    }

    // Unión de claves de privilegio entre todos los programas + subprogramas del menú.
    const colsSet = new Set();
    for (const prog of menu.programas) {
        for (const pp of prog.privilegios) colsSet.add(pp.clave);
        for (const sub of prog.subprogramas) {
            for (const pp of sub.privilegios) colsSet.add(pp.clave);
        }
    }
    const cols = orderedCols(colsSet);

    // Conteo activos/total del bloque.
    let activos = 0;
    let total = 0;
    for (const prog of menu.programas) {
        total += prog.privilegios.length;
        activos += prog.privilegios.filter((p) => p.activo).length;
        for (const sub of prog.subprogramas) {
            total += sub.privilegios.length;
            activos += sub.privilegios.filter((p) => p.activo).length;
        }
    }

    const filas = [];
    for (const prog of menu.programas) {
        filas.push(renderProgRow(prog, cols, false));
        for (const sub of prog.subprogramas) {
            filas.push(renderProgRow(sub, cols, true));
        }
    }

    return (
        `<div class="priv-menublock">` +
        `<div class="priv-menublock__head">` +
        `<span class="priv-menublock__name">${escapeHtml(menu.etiqueta || menu.nombre)}</span>` +
        `<span class="priv-menublock__meta">${activos}/${total} privilegios</span>` +
        `</div>` +
        `<div class="priv-menublock__body">` +
        `<table class="priv-table">` +
        `<thead><tr><th class="priv-table__prog">Programa</th>` +
        cols.map((c) => `<th title="${escapeHtml(c)}">${escapeHtml(c)}</th>`).join("") +
        `</tr></thead>` +
        `<tbody>${filas.join("")}</tbody>` +
        `</table>` +
        `</div>` +
        `</div>`
    );
}

function orderedCols(set) {
    const arr = [...set];
    arr.sort((a, b) => {
        const ia = ORDEN_PRIVS.indexOf(a);
        const ib = ORDEN_PRIVS.indexOf(b);
        if (ia === -1 && ib === -1) return a.localeCompare(b);
        if (ia === -1) return 1;
        if (ib === -1) return -1;
        return ia - ib;
    });
    return arr;
}

function renderProgRow(prog, cols, indent) {
    // Map de clave -> {activo, disponible} para esta fila.
    const map = {};
    for (const p of prog.privilegios) {
        map[p.clave] = p.activo;
    }
    return (
        `<tr class="priv-table__row${indent ? " priv-table__row--sub" : ""}">` +
        `<td class="priv-table__prog">` +
        `<div class="priv-table__progname">${escapeHtml(prog.nombre)}</div>` +
        `<div class="priv-table__progkey">${escapeHtml(prog.clave)}</div>` +
        `</td>` +
        cols
            .map((c) => {
                if (!(c in map)) return `<td><span class="priv-cell__na">—</span></td>`;
                const checked = map[c];
                const boxCls = checked ? "priv-cell__box priv-cell__box--on" : "priv-cell__box";
                return (
                    `<td>` +
                    `<span class="priv-cell" aria-label="${escapeHtml(c)} ${checked ? "asignado" : "no asignado"}">` +
                    `<span class="${boxCls}">${checked ? ICON_CHECK : ""}</span>` +
                    `</span>` +
                    `</td>`
                );
            })
            .join("") +
        `</tr>`
    );
}

// ---------------------------------------------------------------------------
// Exportaciones (PDF / Excel) — gated por privilegio EXP en server
// ---------------------------------------------------------------------------

function descargarExport(formato) {
    if (!state.selectedUserId) return;
    // Navegación directa: el backend manda Content-Disposition: attachment
    // y el browser dispara la descarga sin abrir tab.
    window.location.assign(`${ACCESOS_API}${state.selectedUserId}/${formato}/`);
}

if (btnXlsx) {
    btnXlsx.addEventListener("click", () => descargarExport("xlsx"));
}
if (btnPdf) {
    btnPdf.addEventListener("click", () => descargarExport("pdf"));
}

// ---------------------------------------------------------------------------
// Init
// ---------------------------------------------------------------------------

cargarUsuarios();
