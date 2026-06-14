// OOS V2.0 — Prototipo: componentes UI base, controlados por tokens del tema Bosque.

function fmtMXN(n) {
  return "$" + n.toLocaleString("es-MX");
}

function UIBadge({ t, r, tone, children }) {
  const map = {
    positive: { bg: t.positiveSoft, fg: t.positive },
    negative: { bg: t.negativeSoft, fg: t.negative },
    warn: { bg: t.warnSoft, fg: t.warn },
    primary: { bg: t.primarySoft, fg: t.primary },
    neutral: { bg: t.surfaceAlt, fg: t.textMuted },
  };
  const s = map[tone] || map.neutral;
  return (
    <span
      style={{
        background: s.bg,
        color: s.fg,
        borderRadius: r(99),
        padding: "3px 9px",
        fontSize: 11.5,
        fontWeight: 600,
        whiteSpace: "nowrap",
      }}
    >
      {children}
    </span>
  );
}

function UICard({ t, r, pad, style, children }) {
  return (
    <div
      style={{
        background: t.surface,
        border: "1px solid " + t.border,
        borderRadius: r(t.radius),
        boxShadow: t.shadow,
        padding: pad,
        ...style,
      }}
    >
      {children}
    </div>
  );
}

function UIButton({ t, r, kind, onClick, children, style }) {
  const primary = kind !== "ghost";
  return (
    <button
      onClick={onClick}
      style={{
        fontFamily: t.fontBody,
        background: primary ? t.primary : "transparent",
        color: primary ? t.primaryText : t.textMuted,
        border: primary ? "none" : "1px solid " + t.border,
        borderRadius: r(8),
        padding: primary ? "10px 18px" : "9px 16px",
        fontSize: 13,
        fontWeight: primary ? 650 : 600,
        cursor: "pointer",
        whiteSpace: "nowrap",
        flexShrink: 0,
        ...style,
      }}
    >
      {children}
    </button>
  );
}

function UIChips({ t, r, options, value, onChange }) {
  return (
    <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
      {options.map((o) => {
        const active = o === value;
        return (
          <button
            key={o}
            onClick={() => onChange(o)}
            style={{
              fontFamily: t.fontBody,
              background: active ? t.primarySoft : "transparent",
              color: active ? t.primary : t.textMuted,
              border: "1px solid " + (active ? "transparent" : t.border),
              borderRadius: r(99),
              padding: "6px 14px",
              fontSize: 12.5,
              fontWeight: 600,
              cursor: "pointer",
              whiteSpace: "nowrap",
            }}
          >
            {o}
          </button>
        );
      })}
    </div>
  );
}

function UIField({ t, label, children }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 6, flex: 1, minWidth: 0 }}>
      <label style={{ fontSize: 12, fontWeight: 650, color: t.textMuted }}>{label}</label>
      {children}
    </div>
  );
}

const uiInputStyle = (t, r) => ({
  fontFamily: t.fontBody,
  border: "1px solid " + t.border,
  background: t.bg,
  borderRadius: r(8),
  padding: "10px 12px",
  fontSize: 13.5,
  color: t.text,
  outline: "none",
  width: "100%",
  boxSizing: "border-box",
});

function UIInput({ t, r, value, onChange, placeholder, type }) {
  return (
    <input
      type={type || "text"}
      value={value}
      placeholder={placeholder}
      onChange={(e) => onChange(e.target.value)}
      style={uiInputStyle(t, r)}
    />
  );
}

function UISelect({ t, r, value, onChange, options }) {
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)} style={{ ...uiInputStyle(t, r), cursor: "pointer" }}>
      {options.map((o) => (
        <option key={o} value={o}>{o}</option>
      ))}
    </select>
  );
}

function UIModal({ t, r, title, subtitle, onClose, footer, children, width }) {
  return (
    <div
      onClick={onClose}
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(20,46,32,0.45)",
        display: "grid",
        placeItems: "center",
        zIndex: 100,
        fontFamily: t.fontBody,
      }}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        style={{
          width: width || 540,
          maxWidth: "calc(100vw - 48px)",
          maxHeight: "calc(100vh - 64px)",
          overflow: "auto",
          background: t.surface,
          color: t.text,
          borderRadius: r(t.radius + 4),
          boxShadow: "0 24px 64px rgba(20,46,32,0.25)",
          display: "flex",
          flexDirection: "column",
        }}
      >
        <div style={{ padding: "20px 24px 0", display: "flex", alignItems: "flex-start", gap: 12 }}>
          <div style={{ flex: 1 }}>
            <div style={{ fontFamily: t.fontHead, fontSize: 18, fontWeight: 700, letterSpacing: "-0.01em" }}>{title}</div>
            {subtitle && <div style={{ fontSize: 12.5, color: t.textMuted, marginTop: 2 }}>{subtitle}</div>}
          </div>
          <button
            onClick={onClose}
            aria-label="Cerrar"
            style={{
              background: "transparent",
              border: "none",
              color: t.textFaint,
              fontSize: 18,
              cursor: "pointer",
              padding: 4,
              lineHeight: 1,
            }}
          >
            ✕
          </button>
        </div>
        <div style={{ padding: "18px 24px", display: "flex", flexDirection: "column", gap: 14 }}>{children}</div>
        {footer && (
          <div
            style={{
              padding: "14px 24px 20px",
              borderTop: "1px solid " + t.border,
              display: "flex",
              justifyContent: "flex-end",
              gap: 10,
            }}
          >
            {footer}
          </div>
        )}
      </div>
    </div>
  );
}

const uiThStyle = (t, u, i, rightCols) => ({
  textAlign: rightCols && rightCols.includes(i) ? "right" : "left",
  padding: "8px " + Math.round(20 * u) + "px",
  fontSize: 11,
  letterSpacing: "0.08em",
  textTransform: "uppercase",
  color: t.textFaint,
  fontWeight: 650,
  borderBottom: "1px solid " + t.border,
  background: t.bg,
});

const uiTdStyle = (t, u) => ({
  padding: Math.round(11 * u) + "px " + Math.round(20 * u) + "px",
});

Object.assign(window, {
  fmtMXN,
  UIBadge,
  UICard,
  UIButton,
  UIChips,
  UIField,
  UIInput,
  UISelect,
  UIModal,
  uiInputStyle,
  uiThStyle,
  uiTdStyle,
});
