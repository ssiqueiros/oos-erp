// OOS V2.0 — Prototipo: shell de navegación (sidebar + topbar).

function ShellLogo({ t }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
      <div
        style={{
          width: 30,
          height: 30,
          borderRadius: 8,
          background: t.sideAccent,
          color: t.sideBg,
          display: "grid",
          placeItems: "center",
          fontFamily: t.fontHead,
          fontWeight: 700,
          fontSize: 15,
        }}
      >
        O
      </div>
      <div style={{ lineHeight: 1.1 }}>
        <div style={{ fontFamily: t.fontHead, fontWeight: 700, fontSize: 16, color: t.sideText, letterSpacing: "0.04em" }}>
          OOS
        </div>
        <div style={{ fontSize: 10, color: t.sideMuted, letterSpacing: "0.08em", textTransform: "uppercase" }}>
          ERP · v2.0
        </div>
      </div>
    </div>
  );
}

const SHELL_NAV = [
  { group: "Principal", items: ["Inicio", "Ventas", "Egresos", "Inventarios", "CRM"] },
  { group: "Add-ons", items: ["Facturación CFDI", "Nómina", "Cotizador"] },
  { group: "Empresa", items: ["Reportes", "Configuración"] },
];

function OOSShell({ t, r, active, onNav, children }) {
  return (
    <div
      style={{
        width: "100%",
        height: "100vh",
        display: "flex",
        background: t.bg,
        color: t.text,
        fontFamily: t.fontBody,
        fontSize: 13.5,
        overflow: "hidden",
      }}
    >
      {/* Sidebar */}
      <aside
        style={{
          width: 228,
          flexShrink: 0,
          background: t.sideBg,
          borderRight: "1px solid " + t.sideBorder,
          display: "flex",
          flexDirection: "column",
          padding: "20px 14px 16px",
          gap: 22,
          boxSizing: "border-box",
        }}
      >
        <div style={{ padding: "0 8px" }}>
          <ShellLogo t={t} />
        </div>
        <nav style={{ display: "flex", flexDirection: "column", gap: 18, flex: 1, overflow: "auto" }}>
          {SHELL_NAV.map((g) => (
            <div key={g.group} style={{ display: "flex", flexDirection: "column", gap: 2 }}>
              <div
                style={{
                  fontSize: 10,
                  letterSpacing: "0.1em",
                  textTransform: "uppercase",
                  color: t.sideMuted,
                  padding: "0 10px 6px",
                  fontWeight: 600,
                }}
              >
                {g.group}
              </div>
              {g.items.map((item) => {
                const isActive = item === active;
                return (
                  <div
                    key={item}
                    onClick={() => onNav(item)}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 10,
                      padding: "8px 10px",
                      borderRadius: r(8),
                      background: isActive ? t.sideActiveBg : "transparent",
                      color: isActive ? t.sideActiveText : t.sideText,
                      fontWeight: isActive ? 650 : 450,
                      fontSize: 13.5,
                      cursor: "pointer",
                    }}
                  >
                    <span
                      style={{
                        width: 6,
                        height: 6,
                        borderRadius: "50%",
                        background: isActive ? t.sideAccent : t.sideMuted,
                        opacity: isActive ? 1 : 0.5,
                        flexShrink: 0,
                      }}
                    ></span>
                    {item}
                  </div>
                );
              })}
            </div>
          ))}
        </nav>
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 10,
            padding: "10px 8px 0",
            borderTop: "1px solid " + t.sideBorder,
          }}
        >
          <div
            style={{
              width: 32,
              height: 32,
              borderRadius: "50%",
              background: t.sideActiveBg,
              color: t.sideText,
              display: "grid",
              placeItems: "center",
              fontSize: 12,
              fontWeight: 650,
              border: "1px solid " + t.sideBorder,
              flexShrink: 0,
            }}
          >
            KN
          </div>
          <div style={{ lineHeight: 1.25 }}>
            <div style={{ fontSize: 12.5, fontWeight: 600, color: t.sideText }}>Karina Noyola</div>
            <div style={{ fontSize: 11, color: t.sideMuted }}>Administradora</div>
          </div>
        </div>
      </aside>

      {/* Main */}
      <div style={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0 }}>
        <header
          style={{
            height: 54,
            flexShrink: 0,
            background: t.surface,
            borderBottom: "1px solid " + t.border,
            display: "flex",
            alignItems: "center",
            gap: 14,
            padding: "0 24px",
          }}
        >
          <div
            style={{
              flex: "0 1 320px",
              display: "flex",
              alignItems: "center",
              gap: 8,
              background: t.bg,
              border: "1px solid " + t.border,
              borderRadius: r(8),
              padding: "7px 12px",
              color: t.textFaint,
              fontSize: 13,
            }}
          >
            <span style={{ width: 10, height: 10, border: "1.5px solid " + t.textFaint, borderRadius: "50%", flexShrink: 0 }}></span>
            Buscar cliente, factura, producto…
          </div>
          <div style={{ flex: 1 }}></div>
          <div
            style={{
              border: "1px solid " + t.border,
              borderRadius: r(8),
              padding: "6px 12px",
              fontSize: 12.5,
              fontWeight: 600,
              color: t.textMuted,
              background: t.surface,
              whiteSpace: "nowrap",
            }}
          >
            Junio 2026 ▾
          </div>
          <div style={{ position: "relative", flexShrink: 0 }}>
            <div
              style={{
                width: 32,
                height: 32,
                borderRadius: r(8),
                border: "1px solid " + t.border,
                display: "grid",
                placeItems: "center",
                color: t.textMuted,
                fontSize: 13,
              }}
            >
              ◷
            </div>
            <span
              style={{
                position: "absolute",
                top: -2,
                right: -2,
                width: 8,
                height: 8,
                borderRadius: "50%",
                background: t.negative,
                border: "2px solid " + t.surface,
              }}
            ></span>
          </div>
        </header>
        <main style={{ flex: 1, minHeight: 0, overflow: "auto" }}>{children}</main>
      </div>
    </div>
  );
}

function EmptyModule({ t, r, name, onNav }) {
  return (
    <div
      data-screen-label={"Módulo " + name}
      style={{ height: "100%", display: "grid", placeItems: "center", padding: 24 }}
    >
      <div style={{ textAlign: "center", maxWidth: 380 }}>
        <div
          style={{
            width: 52,
            height: 52,
            borderRadius: r(14),
            background: t.primarySoft,
            color: t.primary,
            display: "grid",
            placeItems: "center",
            fontFamily: t.fontHead,
            fontWeight: 700,
            fontSize: 22,
            margin: "0 auto 16px",
          }}
        >
          {name.charAt(0)}
        </div>
        <div style={{ fontFamily: t.fontHead, fontSize: 19, fontWeight: 700, marginBottom: 6 }}>{name}</div>
        <p style={{ margin: "0 0 18px", color: t.textMuted, fontSize: 13.5, lineHeight: 1.55, textWrap: "pretty" }}>
          Este módulo no forma parte del prototipo. Dime si quieres que lo diseñe a detalle.
        </p>
        <UIButton t={t} r={r} kind="ghost" onClick={() => onNav("Inicio")}>
          ← Volver a Inicio
        </UIButton>
      </div>
    </div>
  );
}

Object.assign(window, { OOSShell, ShellLogo, EmptyModule });
