import { apiDelete, apiGet, apiPost } from "../../api.js";

// ---------------------------------------------------------------------------
// Constantes y contexto
// ---------------------------------------------------------------------------

const root = document.getElementById("cc-root");
const RESP_ID = Number(root.dataset.respId);
const RESP_NOMBRE = root.dataset.respNombre || "";
const PUEDE_MOD = root.dataset.puedeMod === "1";
const PUEDE_ALTA = root.dataset.puedeAlta === "1";
const PUEDE_DEL = root.dataset.puedeDel === "1";

const RESP_API = `/api/seguridad/responsabilidades/${RESP_ID}/`;
const RU_API = "/api/seguridad/responsabilidad-usuarios/";
const USUARIOS_API = "/api/accounts/usuarios/";

// Privilegio "gatekeeper": si se quita CONS, todo lo demás del programa se
// limpia; si se activa cualquier otro, CONS se activa también. Si un programa
// no tiene CONS pero sí otros, se muestra warning porque no se verá en el menú.
const PRIV_GATEKEEPER = "CONS";

const ICON_SVG = (path, size = 14) =>
    `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" ` +
    `stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${path}</svg>`;
const ICON_CHECK = ICON_SVG('<path d="M20 6 9 17l-5-5"/>', 12);
const ICON_TRASH = ICON_SVG(
    '<path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/>' +
        '<path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
);
const ICON_WARN = ICON_SVG(
    '<path d="M12 3 2 21h20L12 3Z"/><path d="M12 10v5M12 18v.5"/>',
    12,
);
const ICON_CHEV_DOWN = ICON_SVG('<path d="m6 9 6 6 6-6"/>', 12);

// ---------------------------------------------------------------------------
// Refs del DOM
// ---------------------------------------------------------------------------

const usrListEl = document.getElementById("cc-usr-list");
const usrListEmptyEl = document.getElementById("cc-usr-list-empty");
const usrSearchEl = document.getElementById("cc-usr-search");
const btnAsignarUsuario = document.getElementById("cc-btn-asignar-usuario");

const emptyEl = document.getElementById("cc-empty");
const detailEl = document.getElementById("cc-detail");
const detailAvatarEl = document.getElementById("cc-detail-avatar");
const detailNombreEl = document.getElementById("cc-detail-nombre");
const detailEmailEl = document.getElementById("cc-detail-email");
const detailCountEl = document.getElementById("cc-detail-count");
const btnRemoveUser = document.getElementById("cc-btn-remove-user");

const btnCopy = document.getElementById("cc-btn-copy");
const btnAsignarTodo = document.getElementById("cc-btn-asignar-todo");
const btnLimpiar = document.getElementById("cc-btn-limpiar");
const warnConsEl = document.getElementById("cc-warn-cons");
const warnConsTextEl = document.getElementById("cc-warn-cons-text");

const matrizEl = document.getElementById("cc-matriz");
const savebarEl = document.getElementById("cc-savebar");
const savebarCountEl = document.getElementById("cc-savebar-count");
const btnCancelar = document.getElementById("cc-btn-cancelar");
const btnGuardar = document.getElementById("cc-btn-guardar");

// Modales
const assignUserModal = document.getElementById("cc-assign-user-modal");
const assignSearchEl = document.getElementById("cc-assign-search");
const assignListEl = document.getElementById("cc-assign-list");
const assignErrorEl = document.getElementById("cc-assign-error");
const assignConfirmBtn = document.getElementById("cc-assign-confirm");

const copyModal = document.getElementById("cc-copy-modal");
const copyListEl = document.getElementById("cc-copy-list");
const copyErrorEl = document.getElementById("cc-copy-error");
const copyConfirmBtn = document.getElementById("cc-copy-confirm");

const confirmRemoveDialog = document.getElementById("cc-confirm-remove-user");
const confirmRemoveTextEl = document.getElementById("cc-confirm-remove-user-text");
const discardModal = document.getElementById("cc-discard-modal");
const discardTextEl = document.getElementById("cc-discard-text");

// ---------------------------------------------------------------------------
// Estado
// ---------------------------------------------------------------------------

const state = {
    estructura: null, // matriz-estructura completa (menús+programas+privs)
    usuarios: [], // ResponsabilidadUsuario list
    selectedRuId: null, // pivote id seleccionado
    selectedRuData: null, // datos del retrieve con privilegios_activos
    // Draft local: map programa_id -> Set de claves de privilegio activas.
    // Mientras hay draft != null hay cambios sin guardar.
    draft: null,
    // Mapas auxiliares precomputados al cargar estructura:
    progToPrivPrograma: {}, // {programa_id: {clave: privilegio_programa_id}}
    privProgramaIdToPair: {}, // {pp_id: {programa_id, clave}}
    // Estado modales
    pendingRemoveRuId: null,
    pendingSwitchToRuId: null,
    assignCandidates: [],
    assignPickedId: null,
    copyCandidates: [],
    copyPickedRuId: null,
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

function hasUnsavedChanges() {
    return state.draft !== null;
}

// ---------------------------------------------------------------------------
// Carga inicial
// ---------------------------------------------------------------------------

async function cargarTodo() {
    try {
        const [estructura, usuarios] = await Promise.all([
            apiGet(`${RESP_API}matriz-estructura/`),
            apiGet(`${RU_API}?responsabilidad=${RESP_ID}&page_size=1000`),
        ]);
        state.estructura = estructura;
        construirMapasPrivilegios();
        state.usuarios = usuarios.results || [];
        renderUsuarios();
    } catch (e) {
        console.error("Error cargando datos:", e);
        usrListEmptyEl.textContent = "Error al cargar los datos.";
    }
}

function construirMapasPrivilegios() {
    state.progToPrivPrograma = {};
    state.privProgramaIdToPair = {};
    for (const menu of state.estructura.menus) {
        for (const prog of menu.programas) {
            const map = {};
            for (const pp of prog.privilegios_disponibles) {
                map[pp.clave] = pp.id;
                state.privProgramaIdToPair[pp.id] = {
                    programa_id: prog.id,
                    clave: pp.clave,
                };
            }
            state.progToPrivPrograma[prog.id] = map;
            for (const sub of prog.subprogramas) {
                const subMap = {};
                for (const pp of sub.privilegios_disponibles) {
                    subMap[pp.clave] = pp.id;
                    state.privProgramaIdToPair[pp.id] = {
                        programa_id: sub.id,
                        clave: pp.clave,
                    };
                }
                state.progToPrivPrograma[sub.id] = subMap;
            }
        }
    }
}

// ---------------------------------------------------------------------------
// Lista de usuarios (aside izquierdo)
// ---------------------------------------------------------------------------

function renderUsuarios() {
    const q = (usrSearchEl.value || "").trim().toLowerCase();
    const filtrados = q
        ? state.usuarios.filter((u) => {
              return (
                  (u.usuario_nombre || "").toLowerCase().includes(q) ||
                  (u.usuario_email || "").toLowerCase().includes(q) ||
                  (u.usuario_username || "").toLowerCase().includes(q)
              );
          })
        : state.usuarios;

    usrListEl.innerHTML = "";
    if (filtrados.length === 0) {
        const msg = state.usuarios.length === 0 ? "Aún no hay usuarios asignados." : "Sin resultados.";
        const div = document.createElement("div");
        div.className = "split-pane__aside-empty";
        div.textContent = msg;
        usrListEl.appendChild(div);
        return;
    }

    filtrados.forEach((u) => {
        const row = document.createElement("div");
        const isActive = u.id === state.selectedRuId;
        row.className = "row-select" + (isActive ? " is-active" : "");
        row.dataset.id = u.id;
        row.setAttribute("role", "option");
        row.setAttribute("aria-selected", isActive ? "true" : "false");
        const nombre = u.usuario_nombre || u.usuario_username || "—";
        const email = u.usuario_email || "";
        const count = Number(u.privilegios_count ?? 0);
        const hue = hueFromString(u.usuario_username || nombre);
        row.innerHTML =
            `<span class="avatar" data-hue="${hue}" aria-hidden="true">${escapeHtml(initials(nombre, email))}</span>` +
            `<div class="row-select__body">` +
            `<div class="row-select__title">${escapeHtml(nombre)}</div>` +
            `<div class="row-select__meta">${escapeHtml(email)}</div>` +
            `</div>` +
            `<div class="row-select__meta" style="text-align: right; opacity: 1;">` +
            `<span class="mono">${count}</span><br><span style="font-size: 10px;">priv.</span>` +
            `</div>`;
        usrListEl.appendChild(row);
    });
}

usrListEl.addEventListener("click", (e) => {
    const row = e.target.closest(".row-select");
    if (!row) return;
    intentarSeleccionarUsuario(Number(row.dataset.id));
});

usrSearchEl.addEventListener("input", renderUsuarios);

function intentarSeleccionarUsuario(ruId) {
    if (state.selectedRuId === ruId) return;
    if (hasUnsavedChanges()) {
        state.pendingSwitchToRuId = ruId;
        discardTextEl.textContent = `Tienes cambios sin guardar para ${state.selectedRuData?.usuario_nombre || "este usuario"}. Si cambias de usuario ahora, los perderás.`;
        discardModal.showModal();
        return;
    }
    seleccionarUsuario(ruId);
}

async function seleccionarUsuario(ruId) {
    state.selectedRuId = ruId;
    state.selectedRuData = null;
    state.draft = null;
    renderUsuarios();
    emptyEl.hidden = true;
    detailEl.hidden = false;
    matrizEl.innerHTML = `<div style="padding: 32px; text-align: center; color: var(--fg-muted);">Cargando…</div>`;
    try {
        const data = await apiGet(`${RU_API}${ruId}/`);
        state.selectedRuData = data;
        renderDetalle();
        renderMatriz();
        actualizarSavebar();
    } catch (e) {
        matrizEl.innerHTML = `<div style="padding: 32px; text-align: center; color: var(--fg-muted);">Error al cargar el usuario.</div>`;
    }
}

discardModal.addEventListener("close", () => {
    const target = state.pendingSwitchToRuId;
    state.pendingSwitchToRuId = null;
    if (discardModal.returnValue === "confirm" && target !== null) {
        state.draft = null;
        seleccionarUsuario(target);
    }
});

// ---------------------------------------------------------------------------
// Detalle del usuario seleccionado
// ---------------------------------------------------------------------------

function renderDetalle() {
    const d = state.selectedRuData;
    if (!d) return;
    const nombre = d.usuario_nombre || d.usuario_username || "—";
    const email = d.usuario_email || "";
    detailNombreEl.textContent = nombre;
    detailEmailEl.textContent = email;
    detailAvatarEl.textContent = initials(nombre, email);
    detailAvatarEl.dataset.hue = hueFromString(d.usuario_username || nombre);
    detailCountEl.textContent = contarPrivilegiosActivos();
}

function contarPrivilegiosActivos() {
    const privs = privsActivos();
    let total = 0;
    for (const set of Object.values(privs)) total += set.size;
    return total;
}

// Retorna el estado efectivo: draft si hay, sino lo del API.
function privsActivos() {
    if (state.draft) return state.draft;
    // Construir desde state.selectedRuData.privilegios_activos.
    const out = {};
    if (state.selectedRuData?.privilegios_activos) {
        for (const item of state.selectedRuData.privilegios_activos) {
            if (!out[item.programa_id]) out[item.programa_id] = new Set();
            out[item.programa_id].add(item.privilegio_clave);
        }
    }
    return out;
}

// Inicia/asegura el draft a partir del estado actual del servidor para empezar
// a modificar sin tocar el cache de selectedRuData.
function asegurarDraft() {
    if (state.draft) return state.draft;
    const base = {};
    if (state.selectedRuData?.privilegios_activos) {
        for (const item of state.selectedRuData.privilegios_activos) {
            if (!base[item.programa_id]) base[item.programa_id] = new Set();
            base[item.programa_id].add(item.privilegio_clave);
        }
    }
    state.draft = base;
    return state.draft;
}

// ---------------------------------------------------------------------------
// Matriz Programa x Privilegio
// ---------------------------------------------------------------------------

function renderMatriz() {
    if (!state.estructura) {
        matrizEl.innerHTML = `<div style="padding: 32px; text-align: center; color: var(--fg-muted);">Sin estructura.</div>`;
        return;
    }
    if (state.estructura.menus.length === 0) {
        matrizEl.innerHTML = `<div style="padding: 32px; text-align: center; color: var(--fg-muted);">Esta responsabilidad no tiene menús configurados. Configúralos primero en <a href="/seguridad/responsabilidades/${RESP_ID}/menus/">Menús</a>.</div>`;
        return;
    }
    const privs = privsActivos();
    const partes = [];
    for (const menu of state.estructura.menus) {
        if (menu.programas.length === 0) continue;
        partes.push(renderMenuBlock(menu, privs));
    }
    matrizEl.innerHTML = partes.join("");
    actualizarWarningCons();
}

function renderMenuBlock(menu, privs) {
    // Columnas dinámicas: unión de privilegios disponibles en este menú.
    const colsSet = new Set();
    for (const prog of menu.programas) {
        for (const pp of prog.privilegios_disponibles) colsSet.add(pp.clave);
        for (const sub of prog.subprogramas) {
            for (const pp of sub.privilegios_disponibles) colsSet.add(pp.clave);
        }
    }
    const cols = orderedCols(colsSet);

    // Contador del bloque.
    let activos = 0;
    let total = 0;
    for (const prog of menu.programas) {
        total += prog.privilegios_disponibles.length;
        const setProg = privs[prog.id] || new Set();
        activos += setProg.size;
        for (const sub of prog.subprogramas) {
            total += sub.privilegios_disponibles.length;
            const setSub = privs[sub.id] || new Set();
            activos += setSub.size;
        }
    }

    const filas = [];
    for (const prog of menu.programas) {
        filas.push(renderProgRow(prog, cols, privs, false));
        for (const sub of prog.subprogramas) {
            filas.push(renderProgRow(sub, cols, privs, true));
        }
    }

    const iconHtml = ""; // el ícono del menú no es crítico aquí; sin extra dep.
    return (
        `<div class="priv-menublock">` +
        `<div class="priv-menublock__head">` +
        `<span class="priv-menublock__icon">${iconHtml || ICON_CHEV_DOWN}</span>` +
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
    const orden = ["CONS", "ALTA", "MOD", "MODIF", "DEL", "BORRAR", "IMPRE", "IMP", "EXP", "IMPORT", "AUTO", "AUTORIZAR"];
    const arr = [...set];
    arr.sort((a, b) => {
        const ia = orden.indexOf(a);
        const ib = orden.indexOf(b);
        if (ia === -1 && ib === -1) return a.localeCompare(b);
        if (ia === -1) return 1;
        if (ib === -1) return -1;
        return ia - ib;
    });
    return arr;
}

function renderProgRow(prog, cols, privs, indent) {
    const setProg = privs[prog.id] || new Set();
    const hasCons = setProg.has(PRIV_GATEKEEPER);
    const hasOther = [...setProg].some((p) => p !== PRIV_GATEKEEPER);
    const warn = hasOther && !hasCons;
    const warnHtml = warn
        ? `<span class="priv-table__warn" title="Sin CONS no se ve en el menú">${ICON_WARN}</span>`
        : "";
    const disponibles = new Set(prog.privilegios_disponibles.map((pp) => pp.clave));

    return (
        `<tr class="priv-table__row${indent ? " priv-table__row--sub" : ""}">` +
        `<td class="priv-table__prog">` +
        `<div class="priv-table__progname">${escapeHtml(prog.nombre)}${warnHtml}</div>` +
        `<div class="priv-table__progkey">${escapeHtml(prog.clave)}</div>` +
        `</td>` +
        cols
            .map((c) => {
                if (!disponibles.has(c)) return `<td><span class="priv-cell__na">—</span></td>`;
                const checked = setProg.has(c);
                const editable = PUEDE_MOD ? "" : "disabled";
                return (
                    `<td>` +
                    `<label class="priv-cell">` +
                    `<input type="checkbox" data-prog-id="${prog.id}" data-clave="${escapeHtml(c)}" ${checked ? "checked" : ""} ${editable}>` +
                    `<span class="priv-cell__box">${checked ? ICON_CHECK : ""}</span>` +
                    `</label>` +
                    `</td>`
                );
            })
            .join("") +
        `</tr>`
    );
}

matrizEl.addEventListener("change", (e) => {
    const cb = e.target.closest('input[type="checkbox"][data-prog-id]');
    if (!cb || !PUEDE_MOD) return;
    const progId = Number(cb.dataset.progId);
    const clave = cb.dataset.clave;
    togglePriv(progId, clave);
});

function togglePriv(progId, clave) {
    const draft = asegurarDraft();
    let set = draft[progId] ? new Set(draft[progId]) : new Set();
    if (clave === PRIV_GATEKEEPER) {
        // Quitar CONS → quita todo. Activar CONS → solo activa CONS.
        if (set.has(PRIV_GATEKEEPER)) {
            set = new Set();
        } else {
            set = new Set([PRIV_GATEKEEPER]);
        }
    } else {
        if (set.has(clave)) {
            set.delete(clave);
        } else {
            set.add(clave);
            set.add(PRIV_GATEKEEPER); // si activas otro, CONS se activa solo
        }
    }
    if (set.size === 0) delete draft[progId];
    else draft[progId] = set;
    detailCountEl.textContent = contarPrivilegiosActivos();
    renderMatriz();
    actualizarSavebar();
}

function actualizarWarningCons() {
    const privs = privsActivos();
    const programasSinCons = [];
    for (const menu of state.estructura?.menus || []) {
        for (const prog of menu.programas) {
            const setProg = privs[prog.id] || new Set();
            const hasOther = [...setProg].some((p) => p !== PRIV_GATEKEEPER);
            if (hasOther && !setProg.has(PRIV_GATEKEEPER)) {
                programasSinCons.push(prog.nombre);
            }
        }
    }
    if (programasSinCons.length === 0) {
        warnConsEl.hidden = true;
        return;
    }
    warnConsEl.hidden = false;
    const n = programasSinCons.length;
    warnConsTextEl.textContent = `${n} programa${n === 1 ? "" : "s"} sin CONS — no se ver${n === 1 ? "á" : "án"} en el menú`;
    warnConsEl.title = programasSinCons.join(", ");
}

// ---------------------------------------------------------------------------
// Save bar
// ---------------------------------------------------------------------------

function actualizarSavebar() {
    if (!savebarEl) return;
    if (!hasUnsavedChanges()) {
        savebarEl.hidden = true;
        return;
    }
    savebarEl.hidden = false;
    const count = contarPrivilegiosActivos();
    savebarCountEl.textContent = `(${count} privilegios)`;
}

if (btnCancelar) {
    btnCancelar.addEventListener("click", () => {
        state.draft = null;
        renderMatriz();
        renderDetalle();
        actualizarSavebar();
    });
}

if (btnGuardar) {
    btnGuardar.addEventListener("click", async () => {
        if (!state.selectedRuId || !state.draft) return;
        // Convertir draft a lista de privilegio_programa_ids.
        const ids = [];
        for (const [progIdStr, set] of Object.entries(state.draft)) {
            const progId = Number(progIdStr);
            const map = state.progToPrivPrograma[progId] || {};
            for (const clave of set) {
                if (map[clave]) ids.push(map[clave]);
            }
        }
        btnGuardar.disabled = true;
        const orig = btnGuardar.innerHTML;
        btnGuardar.textContent = "Guardando…";
        try {
            await apiPost(`${RU_API}${state.selectedRuId}/set-privilegios/`, {
                privilegio_programa_ids: ids,
            });
            state.draft = null;
            // Recargar el usuario para tener datos frescos.
            const data = await apiGet(`${RU_API}${state.selectedRuId}/`);
            state.selectedRuData = data;
            // Actualizar count en la lista lateral.
            const idx = state.usuarios.findIndex((u) => u.id === state.selectedRuId);
            if (idx >= 0) state.usuarios[idx].privilegios_count = ids.length;
            renderUsuarios();
            renderDetalle();
            renderMatriz();
            actualizarSavebar();
        } catch (e) {
            const msg = (e.body && e.body.detail) || e.message;
            alert(`No se pudo guardar: ${msg}`);
        } finally {
            btnGuardar.disabled = false;
            btnGuardar.innerHTML = orig;
        }
    });
}

// ---------------------------------------------------------------------------
// Acciones masivas
// ---------------------------------------------------------------------------

if (btnAsignarTodo) {
    btnAsignarTodo.addEventListener("click", () => {
        const draft = asegurarDraft();
        // Para cada programa/subprograma, asignar todos los privilegios disponibles.
        for (const menu of state.estructura.menus) {
            for (const prog of menu.programas) {
                if (prog.privilegios_disponibles.length > 0) {
                    draft[prog.id] = new Set(prog.privilegios_disponibles.map((pp) => pp.clave));
                }
                for (const sub of prog.subprogramas) {
                    if (sub.privilegios_disponibles.length > 0) {
                        draft[sub.id] = new Set(sub.privilegios_disponibles.map((pp) => pp.clave));
                    }
                }
            }
        }
        renderMatriz();
        renderDetalle();
        actualizarSavebar();
    });
}

if (btnLimpiar) {
    btnLimpiar.addEventListener("click", () => {
        state.draft = {};
        renderMatriz();
        renderDetalle();
        actualizarSavebar();
    });
}

// ---------------------------------------------------------------------------
// Modal: asignar usuario
// ---------------------------------------------------------------------------

async function abrirAsignarUsuarioModal() {
    assignErrorEl.hidden = true;
    state.assignPickedId = null;
    assignConfirmBtn.disabled = true;
    assignSearchEl.value = "";
    assignListEl.innerHTML = `<div style="padding: 24px 0; text-align: center; color: var(--fg-muted);">Cargando…</div>`;
    assignUserModal.showModal();
    try {
        // Catálogo: usuarios con estado 'active' del sistema (excluye pending/inactive).
        const data = await apiGet(`${USUARIOS_API}?estado=active&page_size=10000`);
        const todos = data.results || [];
        const asignados = new Set(state.usuarios.map((u) => u.usuario));
        state.assignCandidates = todos.filter((u) => !asignados.has(u.id));
        renderAssignList("");
    } catch (e) {
        assignListEl.innerHTML = `<div style="padding: 24px 0; text-align: center; color: var(--fg-muted);">Error al cargar usuarios.</div>`;
    }
}

function renderAssignList(query) {
    const q = (query || "").trim().toLowerCase();
    const filtrados = q
        ? state.assignCandidates.filter((u) => {
              const nombre = ((u.first_name || "") + " " + (u.last_name || "")).trim();
              return (
                  nombre.toLowerCase().includes(q) ||
                  (u.username || "").toLowerCase().includes(q) ||
                  (u.email || "").toLowerCase().includes(q)
              );
          })
        : state.assignCandidates;

    if (filtrados.length === 0) {
        const msg =
            state.assignCandidates.length === 0
                ? `Todos los usuarios activos ya están asignados a esta responsabilidad.`
                : "Sin resultados.";
        assignListEl.innerHTML = `<div style="padding: 24px 0; text-align: center; color: var(--fg-muted);">${msg}</div>`;
        return;
    }

    assignListEl.innerHTML = filtrados
        .map((u) => {
            const active = u.id === state.assignPickedId;
            const nombre = ((u.first_name || "") + " " + (u.last_name || "")).trim() || u.username;
            const hue = hueFromString(u.username || nombre);
            return (
                `<label class="row-select${active ? " is-active" : ""}" data-id="${u.id}" style="cursor: pointer;">` +
                `<input type="radio" name="assignuser" ${active ? "checked" : ""} data-id="${u.id}" style="margin-left: 12px;">` +
                `<span class="avatar" data-hue="${hue}" aria-hidden="true">${escapeHtml(initials(nombre, u.email))}</span>` +
                `<div class="row-select__body">` +
                `<div class="row-select__title">${escapeHtml(nombre)}</div>` +
                `<div class="row-select__meta">${escapeHtml(u.email || "")} · <span class="mono">${escapeHtml(u.username)}</span></div>` +
                `</div>` +
                `</label>`
            );
        })
        .join("");
}

assignListEl.addEventListener("change", (e) => {
    const radio = e.target.closest('input[type="radio"][name="assignuser"]');
    if (!radio) return;
    state.assignPickedId = Number(radio.dataset.id);
    assignConfirmBtn.disabled = false;
    renderAssignList(assignSearchEl.value);
});

assignSearchEl.addEventListener("input", () => renderAssignList(assignSearchEl.value));

assignConfirmBtn.addEventListener("click", async () => {
    if (!state.assignPickedId) return;
    assignConfirmBtn.disabled = true;
    assignErrorEl.hidden = true;
    try {
        const created = await apiPost(RU_API, {
            responsabilidad: RESP_ID,
            usuario: state.assignPickedId,
        });
        assignUserModal.close();
        // Recargar lista y seleccionar al nuevo.
        const data = await apiGet(`${RU_API}?responsabilidad=${RESP_ID}&page_size=1000`);
        state.usuarios = data.results || [];
        renderUsuarios();
        seleccionarUsuario(created.id);
    } catch (e) {
        const body = e.body || {};
        const msg = body.detail || body.usuario || body.non_field_errors || e.message;
        assignErrorEl.textContent = Array.isArray(msg) ? msg.join(" ") : String(msg);
        assignErrorEl.hidden = false;
        assignConfirmBtn.disabled = false;
    }
});

if (btnAsignarUsuario) {
    btnAsignarUsuario.addEventListener("click", abrirAsignarUsuarioModal);
}

// ---------------------------------------------------------------------------
// Modal: copiar de otro usuario
// ---------------------------------------------------------------------------

function abrirCopyModal() {
    copyErrorEl.hidden = true;
    state.copyPickedRuId = null;
    copyConfirmBtn.disabled = true;
    const otros = state.usuarios.filter((u) => u.id !== state.selectedRuId);
    state.copyCandidates = otros;
    renderCopyList();
    copyModal.showModal();
}

function renderCopyList() {
    if (state.copyCandidates.length === 0) {
        copyListEl.innerHTML = `<div style="padding: 24px 0; text-align: center; color: var(--fg-muted);">No hay otros usuarios asignados a esta responsabilidad.</div>`;
        return;
    }
    copyListEl.innerHTML = state.copyCandidates
        .map((u) => {
            const active = u.id === state.copyPickedRuId;
            const nombre = u.usuario_nombre || u.usuario_username || "—";
            const email = u.usuario_email || "";
            const count = Number(u.privilegios_count ?? 0);
            const hue = hueFromString(u.usuario_username || nombre);
            return (
                `<label class="row-select${active ? " is-active" : ""}" data-id="${u.id}" style="cursor: pointer;">` +
                `<input type="radio" name="copysrc" ${active ? "checked" : ""} data-id="${u.id}" style="margin-left: 12px;">` +
                `<span class="avatar" data-hue="${hue}" aria-hidden="true">${escapeHtml(initials(nombre, email))}</span>` +
                `<div class="row-select__body">` +
                `<div class="row-select__title">${escapeHtml(nombre)}</div>` +
                `<div class="row-select__meta">${escapeHtml(email)}</div>` +
                `</div>` +
                `<div class="row-select__meta" style="text-align: right; opacity: 1;"><span class="mono">${count}</span> priv.</div>` +
                `</label>`
            );
        })
        .join("");
}

copyListEl.addEventListener("change", (e) => {
    const radio = e.target.closest('input[type="radio"][name="copysrc"]');
    if (!radio) return;
    state.copyPickedRuId = Number(radio.dataset.id);
    copyConfirmBtn.disabled = false;
    renderCopyList();
});

copyConfirmBtn.addEventListener("click", async () => {
    if (!state.copyPickedRuId || !state.selectedRuId) return;
    copyConfirmBtn.disabled = true;
    copyErrorEl.hidden = true;
    try {
        await apiPost(`${RU_API}${state.selectedRuId}/copiar-de/`, {
            source_responsabilidad_usuario_id: state.copyPickedRuId,
        });
        copyModal.close();
        // Recargar usuario y matriz; cualquier draft anterior se descarta.
        state.draft = null;
        const data = await apiGet(`${RU_API}${state.selectedRuId}/`);
        state.selectedRuData = data;
        // Refrescar count del usuario actual en la lista.
        const idx = state.usuarios.findIndex((u) => u.id === state.selectedRuId);
        if (idx >= 0)
            state.usuarios[idx].privilegios_count =
                state.selectedRuData.privilegios_activos.length;
        renderUsuarios();
        renderDetalle();
        renderMatriz();
        actualizarSavebar();
    } catch (e) {
        const body = e.body || {};
        const msg = body.detail || e.message;
        copyErrorEl.textContent = String(msg);
        copyErrorEl.hidden = false;
        copyConfirmBtn.disabled = false;
    }
});

if (btnCopy) {
    btnCopy.addEventListener("click", abrirCopyModal);
}

// ---------------------------------------------------------------------------
// Remover usuario de la responsabilidad
// ---------------------------------------------------------------------------

if (btnRemoveUser) {
    btnRemoveUser.addEventListener("click", () => {
        if (!state.selectedRuData) return;
        const nombre =
            state.selectedRuData.usuario_nombre ||
            state.selectedRuData.usuario_username ||
            "este usuario";
        const count = contarPrivilegiosActivos();
        const colofon =
            count > 0
                ? ` Se eliminarán también sus ${count} privilegio${count === 1 ? "" : "s"} en esta responsabilidad.`
                : "";
        confirmRemoveTextEl.textContent = `¿Confirmas remover a ${nombre} de "${RESP_NOMBRE}"?${colofon} El usuario sigue existiendo en el sistema.`;
        state.pendingRemoveRuId = state.selectedRuId;
        confirmRemoveDialog.showModal();
    });
}

confirmRemoveDialog.addEventListener("close", async () => {
    const id = state.pendingRemoveRuId;
    state.pendingRemoveRuId = null;
    if (confirmRemoveDialog.returnValue !== "confirm" || !id) return;
    try {
        await apiDelete(`${RU_API}${id}/`);
        state.draft = null;
        state.selectedRuId = null;
        state.selectedRuData = null;
        emptyEl.hidden = false;
        detailEl.hidden = true;
        const data = await apiGet(`${RU_API}?responsabilidad=${RESP_ID}&page_size=1000`);
        state.usuarios = data.results || [];
        renderUsuarios();
        actualizarSavebar();
    } catch (e) {
        const msg = (e.body && e.body.detail) || e.message;
        alert(`No se pudo remover: ${msg}`);
    }
});

// ---------------------------------------------------------------------------
// Init
// ---------------------------------------------------------------------------

cargarTodo();
