// OOS V2.0 — Prototipo: pantalla CRM (lista de clientes + detalle).

const CRM_CLIENTES = [
  {
    id: "iber", nombre: "Íbericos MTY, S.A. de C.V.", rfc: "IMT150612QX8", contacto: "Laura Sepúlveda",
    email: "laura@ibericosmty.mx", tel: "81 1234 5678", saldo: 24180, comprasAnio: 412300,
    facturas: [
      { folio: "F-2231", fecha: "12 jun 2026", monto: 12480, estatus: "Timbrada", tone: "primary" },
      { folio: "F-2226", fecha: "9 jun 2026", monto: 7340, estatus: "Pagada", tone: "positive" },
      { folio: "F-2218", fecha: "2 jun 2026", monto: 24180, estatus: "Pendiente", tone: "warn" },
    ],
  },
  {
    id: "nova", nombre: "Novasi Group", rfc: "NGR090218JK2", contacto: "Rodrigo Anaya",
    email: "ranaya@novasi.com", tel: "81 8765 4321", saldo: 78900, comprasAnio: 286500,
    facturas: [
      { folio: "F-2230", fecha: "11 jun 2026", monto: 38500, estatus: "Pagada", tone: "positive" },
      { folio: "F-2225", fecha: "8 jun 2026", monto: 22000, estatus: "Pendiente", tone: "warn" },
      { folio: "F-2204", fecha: "28 may 2026", monto: 56900, estatus: "Vencida", tone: "negative" },
    ],
  },
  {
    id: "garza", nombre: "Distribuidora Garza", rfc: "DGA121104PL5", contacto: "Marcela Garza",
    email: "compras@distgarza.mx", tel: "81 2468 1357", saldo: 75320, comprasAnio: 198400,
    facturas: [
      { folio: "F-2229", fecha: "10 jun 2026", monto: 56900, estatus: "Pendiente", tone: "warn" },
      { folio: "F-2224", fecha: "6 jun 2026", monto: 31250, estatus: "Timbrada", tone: "primary" },
      { folio: "F-2199", fecha: "25 may 2026", monto: 18420, estatus: "Pendiente", tone: "warn" },
    ],
  },
  {
    id: "cantera", nombre: "Café La Cantera", rfc: "CCA180722WE9", contacto: "Sofía Treviño",
    email: "sofia@cafelacantera.mx", tel: "81 1357 2468", saldo: 9800, comprasAnio: 64200,
    facturas: [
      { folio: "F-2228", fecha: "10 jun 2026", monto: 4250, estatus: "Cancelada", tone: "negative" },
      { folio: "F-2223", fecha: "5 jun 2026", monto: 3180, estatus: "Pagada", tone: "positive" },
      { folio: "F-2190", fecha: "20 may 2026", monto: 9800, estatus: "Vencida", tone: "negative" },
    ],
  },
  {
    id: "empnorte", nombre: "Empaques del Norte", rfc: "ENO050330TR1", contacto: "Héctor Salinas",
    email: "hsalinas@empnorte.com", tel: "81 9753 8642", saldo: 0, comprasAnio: 112800,
    facturas: [
      { folio: "F-2227", fecha: "9 jun 2026", monto: 18900, estatus: "Pagada", tone: "positive" },
    ],
  },
];

function crmIniciales(nombre) {
  return nombre
    .split(" ")
    .filter((w) => w.length > 2)
    .slice(0, 2)
    .map((w) => w.charAt(0))
    .join("")
    .toUpperCase();
}

function ClientesScreen({ t, u, r }) {
  const pad = Math.round(22 * u);
  const gap = Math.round(18 * u);
  const numStyle = { fontFamily: t.fontNum, fontVariantNumeric: "tabular-nums" };

  const [sel, setSel] = React.useState(CRM_CLIENTES[0].id);
  const [busca, setBusca] = React.useState("");

  const lista = CRM_CLIENTES.filter(
    (c) => busca.trim() === "" || c.nombre.toLowerCase().includes(busca.trim().toLowerCase())
  );
  const c = CRM_CLIENTES.find((x) => x.id === sel) || CRM_CLIENTES[0];

  return (
    <div
      data-screen-label="CRM"
      style={{ padding: pad + "px 24px", display: "flex", flexDirection: "column", gap: gap, minHeight: "100%", boxSizing: "border-box" }}
    >
      {/* Encabezado */}
      <div style={{ display: "flex", alignItems: "flex-end", gap: 16 }}>
        <div style={{ flex: 1 }}>
          <h1 style={{ margin: 0, fontFamily: t.fontHead, fontSize: Math.round(24 * u) + 2, fontWeight: 700, letterSpacing: "-0.01em" }}>
            CRM
          </h1>
          <p style={{ margin: "4px 0 0", color: t.textMuted, fontSize: 13 }}>
            {CRM_CLIENTES.length} clientes activos · {fmtMXN(CRM_CLIENTES.reduce((a, x) => a + x.saldo, 0))} por cobrar
          </p>
        </div>
        <UIButton t={t} r={r}>+ Nuevo cliente</UIButton>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "minmax(280px, 1fr) 2fr", gap: gap, flex: 1, minHeight: 0 }}>
        {/* Lista */}
        <UICard t={t} r={r} pad={"0"} style={{ overflow: "hidden", display: "flex", flexDirection: "column" }}>
          <div style={{ padding: "14px 14px 10px" }}>
            <UIInput t={t} r={r} value={busca} onChange={setBusca} placeholder="Buscar cliente…" />
          </div>
          <div style={{ overflow: "auto", flex: 1 }}>
            {lista.map((x) => {
              const activo = x.id === sel;
              return (
                <div
                  key={x.id}
                  onClick={() => setSel(x.id)}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 12,
                    padding: "12px 16px",
                    cursor: "pointer",
                    background: activo ? t.primarySoft : "transparent",
                    borderLeft: "3px solid " + (activo ? t.primary : "transparent"),
                  }}
                >
                  <div
                    style={{
                      width: 36,
                      height: 36,
                      borderRadius: "50%",
                      background: activo ? t.primary : t.surfaceAlt,
                      color: activo ? t.primaryText : t.textMuted,
                      display: "grid",
                      placeItems: "center",
                      fontSize: 12,
                      fontWeight: 700,
                      flexShrink: 0,
                    }}
                  >
                    {crmIniciales(x.nombre)}
                  </div>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontWeight: 600, fontSize: 13, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{x.nombre}</div>
                    <div style={{ fontSize: 11.5, color: t.textFaint }}>{x.contacto}</div>
                  </div>
                  <div style={{ ...numStyle, fontSize: 12.5, fontWeight: 650, color: x.saldo > 0 ? t.warn : t.textFaint }}>
                    {x.saldo > 0 ? fmtMXN(x.saldo) : "—"}
                  </div>
                </div>
              );
            })}
            {lista.length === 0 && (
              <div style={{ padding: "28px 20px", textAlign: "center", color: t.textFaint, fontSize: 13 }}>
                Sin resultados para "{busca}".
              </div>
            )}
          </div>
        </UICard>

        {/* Detalle */}
        <UICard t={t} r={r} pad={Math.round(24 * u) + "px"} style={{ display: "flex", flexDirection: "column", gap: Math.round(20 * u), minWidth: 0 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
            <div
              style={{
                width: 48,
                height: 48,
                borderRadius: "50%",
                background: t.primarySoft,
                color: t.primary,
                display: "grid",
                placeItems: "center",
                fontSize: 16,
                fontWeight: 700,
                flexShrink: 0,
              }}
            >
              {crmIniciales(c.nombre)}
            </div>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ fontFamily: t.fontHead, fontSize: 18, fontWeight: 700, letterSpacing: "-0.01em" }}>{c.nombre}</div>
              <div style={{ fontSize: 12.5, color: t.textMuted, fontFamily: t.fontNum }}>RFC {c.rfc}</div>
            </div>
            <UIButton t={t} r={r} kind="ghost">Editar</UIButton>
            <UIButton t={t} r={r}>+ Nueva venta</UIButton>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: gap }}>
            <div style={{ background: t.bg, border: "1px solid " + t.border, borderRadius: r(t.radius), padding: "14px 16px" }}>
              <div style={{ fontSize: 11.5, color: t.textFaint, fontWeight: 600, marginBottom: 4 }}>Saldo por cobrar</div>
              <div style={{ ...numStyle, fontSize: 19, fontWeight: 700, color: c.saldo > 0 ? t.warn : t.text }}>{fmtMXN(c.saldo)}</div>
            </div>
            <div style={{ background: t.bg, border: "1px solid " + t.border, borderRadius: r(t.radius), padding: "14px 16px" }}>
              <div style={{ fontSize: 11.5, color: t.textFaint, fontWeight: 600, marginBottom: 4 }}>Compras 2026</div>
              <div style={{ ...numStyle, fontSize: 19, fontWeight: 700 }}>{fmtMXN(c.comprasAnio)}</div>
            </div>
            <div style={{ background: t.bg, border: "1px solid " + t.border, borderRadius: r(t.radius), padding: "14px 16px" }}>
              <div style={{ fontSize: 11.5, color: t.textFaint, fontWeight: 600, marginBottom: 4 }}>Contacto</div>
              <div style={{ fontSize: 13, fontWeight: 600 }}>{c.contacto}</div>
              <div style={{ fontSize: 11.5, color: t.textMuted }}>{c.email} · {c.tel}</div>
            </div>
          </div>

          <div style={{ flex: 1, minHeight: 0 }}>
            <div style={{ fontFamily: t.fontHead, fontWeight: 650, fontSize: 15, marginBottom: 10 }}>Facturas recientes</div>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
              <thead>
                <tr>
                  {["Folio", "Fecha", "Monto", "Estatus"].map((h, i) => (
                    <th key={h} style={uiThStyle(t, u, i, [2])}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {c.facturas.map((f) => (
                  <tr key={f.folio} style={{ borderBottom: "1px solid " + t.border }}>
                    <td style={{ ...uiTdStyle(t, u), ...numStyle, color: t.textMuted, fontSize: 12.5 }}>{f.folio}</td>
                    <td style={{ ...uiTdStyle(t, u), color: t.textMuted }}>{f.fecha}</td>
                    <td style={{ ...uiTdStyle(t, u), ...numStyle, textAlign: "right", fontWeight: 650 }}>{fmtMXN(f.monto)}</td>
                    <td style={uiTdStyle(t, u)}>
                      <UIBadge t={t} r={r} tone={f.tone}>{f.estatus}</UIBadge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </UICard>
      </div>
    </div>
  );
}

window.ClientesScreen = ClientesScreen;
