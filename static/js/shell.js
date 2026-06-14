// OOS Sistemas — shell de la aplicación.
// Toggle sidebar (colapsado/expandido), toggle tema (light/dark),
// densidad (compact/default/comfortable), color de acento, y tweaks panel.
// Estado persistido en localStorage.

const STORAGE_KEY = 'oos-shell-prefs';

const defaults = {
    theme: 'light',
    density: 'default',
    accent: '#1E7A4B',
    sidebar: 'expanded',
    openGroups: [],
};

function loadPrefs() {
    try {
        const raw = localStorage.getItem(STORAGE_KEY);
        if (!raw) return { ...defaults };
        const stored = JSON.parse(raw);
        // Migración tras el rebrand: descartar el acento dorado anterior
        // (#EFC92E) para que tome el verde OOS por defecto.
        if (stored.accent === '#EFC92E') delete stored.accent;
        return { ...defaults, ...stored };
    } catch {
        return { ...defaults };
    }
}

function savePrefs(prefs) {
    try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(prefs));
    } catch {
        // ignore
    }
}

function applyPrefs(prefs) {
    const html = document.documentElement;
    html.setAttribute('data-theme', prefs.theme);
    html.setAttribute('data-density', prefs.density);

    if (prefs.accent && prefs.accent !== '#1E7A4B') {
        html.style.setProperty('--oos-primary', prefs.accent);
    } else {
        html.style.removeProperty('--oos-primary');
    }

    const app = document.getElementById('app-shell');
    if (app) app.setAttribute('data-sidebar', prefs.sidebar);

    const sidebar = document.getElementById('sidebar');
    if (sidebar) sidebar.setAttribute('data-collapsed', prefs.sidebar === 'collapsed' ? 'true' : 'false');

    // Theme icons en topbar
    document.querySelectorAll('[data-theme-icon]').forEach(el => {
        el.hidden = el.dataset.themeIcon !== prefs.theme;
    });

    // Tweaks panel: marcar opciones activas
    document.querySelectorAll('.tweaks__seg').forEach(group => {
        const key = group.dataset.tweak;
        group.querySelectorAll('button').forEach(btn => {
            btn.classList.toggle('active', btn.dataset.value === String(prefs[key]));
        });
    });
    document.querySelectorAll('.tweaks__chips').forEach(group => {
        const key = group.dataset.tweak;
        group.querySelectorAll('button').forEach(btn => {
            btn.classList.toggle('active', btn.dataset.value === String(prefs[key]));
        });
    });

    // Re-aplicar grupos abiertos del sidebar
    document.querySelectorAll('.nav-group[data-group]').forEach(g => {
        g.classList.toggle('open', prefs.openGroups.includes(g.dataset.group));
    });
}

function init() {
    const prefs = loadPrefs();
    applyPrefs(prefs);

    // Toggle sidebar — botones en sidebar y topbar
    const toggleSidebar = () => {
        prefs.sidebar = prefs.sidebar === 'collapsed' ? 'expanded' : 'collapsed';
        savePrefs(prefs);
        applyPrefs(prefs);
    };
    document.getElementById('sidebar-collapse-top')?.addEventListener('click', toggleSidebar);
    document.getElementById('topbar-toggle-sidebar')?.addEventListener('click', toggleSidebar);

    // Toggle tema (botón topbar)
    document.getElementById('topbar-toggle-theme')?.addEventListener('click', () => {
        prefs.theme = prefs.theme === 'light' ? 'dark' : 'light';
        savePrefs(prefs);
        applyPrefs(prefs);
    });

    // Toggle tweaks panel
    const panel = document.getElementById('tweaks-panel');
    document.getElementById('topbar-toggle-tweaks')?.addEventListener('click', () => {
        if (panel) panel.hidden = !panel.hidden;
    });
    document.getElementById('tweaks-close')?.addEventListener('click', () => {
        if (panel) panel.hidden = true;
    });

    // Reset tweaks
    document.getElementById('tweaks-reset')?.addEventListener('click', () => {
        Object.assign(prefs, {
            theme: defaults.theme,
            density: defaults.density,
            accent: defaults.accent,
        });
        savePrefs(prefs);
        applyPrefs(prefs);
    });

    // Tweaks: cambiar valor al hacer clic en un segmento o chip
    document.querySelectorAll('.tweaks__seg, .tweaks__chips').forEach(group => {
        const key = group.dataset.tweak;
        group.addEventListener('click', e => {
            const btn = e.target.closest('button[data-value]');
            if (!btn) return;
            prefs[key] = btn.dataset.value;
            savePrefs(prefs);
            applyPrefs(prefs);
        });
    });

    // Toggle de grupos en sidebar (Seguridad, Inventarios, Operaciones)
    document.querySelectorAll('[data-toggle-group]').forEach(btn => {
        btn.addEventListener('click', e => {
            e.preventDefault();
            const groupKey = btn.dataset.toggleGroup;
            const group = btn.closest('.nav-group');
            if (!group) return;
            const isOpen = group.classList.toggle('open');
            const set = new Set(prefs.openGroups);
            if (isOpen) set.add(groupKey); else set.delete(groupKey);
            prefs.openGroups = Array.from(set);
            savePrefs(prefs);
        });
    });
}

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
} else {
    init();
}
