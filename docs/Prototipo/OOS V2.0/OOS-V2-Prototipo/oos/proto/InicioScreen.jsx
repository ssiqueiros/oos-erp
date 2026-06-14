// OOS V2.0 — Prototipo: pantalla de Inicio (dashboard).

function InicioScreen({ t, u, r, onNav }) {
  const pad = Math.round(22 * u);
  const gap = Math.round(18 * u);
  const numStyle = { fontFamily: t.fontNum, fontVariantNumeric: "tabular-nums" };

  const kpis = [
    { label: "Ventas del mes", value: fmtMXN(486250), badge: { tone: "positive", text: "+12.4% vs mayo" } },
    { label: "Egresos del mes", value: fmtMXN(212980), badge: { tone: "positive", text: "−3.1% vs mayo" } },
    { label: "Por cobrar", value: fmtMXN(138400), badge: { tone: "warn", text: "3 facturas vencidas" } },
    { label: "Valor de inventario", value: fmtMXN(1243600), badge: { tone: "neutral", text: "412 SKUs" } },
  ];

  const meses = ["Ene", "Feb", "Mar", "Abr", "May", "Jun"];
  const ventas = [318, 342, 296, 401, 433, 486];
  const egresos = [205, 188, 224, 198, 231, 213];
  const maxV = 486;
  const chartH = Math.round(150 * u);

  const porVencer = [
    { cliente: "Novasi Group", folio: "F-2204", monto: 56900, nota: "Vencida · 5 días", tone: "negative" },
    { cliente: "Café La Cantera", folio: "F-2190", monto: 9800, nota: "Vencida · 2 días", tone: "negative" },
    { cliente: "Íbericos MTY", folio: "F-2218", monto: 24180, nota: "Vence en 3 días", tone: "warn" },
    { cliente: "Dist. Garza", folio: "F-2199", monto: 18420, nota: "Vence en 12 días", tone: "neutral" },
  ];

  const movs = [
    { folio: "F-2231", cliente: "Íbericos MTY", concepto: "Venta mostrador", fecha: "12 jun 2026", monto: 12480, estatus: "Timbrada", tone: "primary" },
    { folio: "F-2230", cliente: "Novasi Group", concepto: "Servicio mensual", fecha: "11 jun 2026", monto: 38500, estatus: "Pagada", tone: "positive" },
    { folio: "E-0917", cliente: "Empaques del Norte", concepto: "Compra de insumos", fecha: "11 jun 2026", monto: -21340, estatus: "Pagada", tone: "positive" },
    { folio: "F-2229", cliente: "Distribuidora Garza", concepto: "Pedido #4471", fecha: "10 jun 2026", monto: 56900, estatus: "Pendiente", tone: "warn" },
    { folio: "F-2228", cliente: "Café La Cantera", concepto: "Venta mostrador", fecha: "10 jun 2026", monto: 4250, estatus: "Cancelada", tone: "negative" },
  ];

  return (
    <div
      data-screen-label="Inicio"
      style={{ padding: pad + "px 24px", display: "flex", flexDirection: "column", gap: gap, minHeight: "100%", boxSizing: "border-box" }}
    >
      {/* Encabezado */}
      <div style={{ display: "flex", alignItems: "flex-end", gap: 16 }}>
        <div style={{ flex: 1 }}>
          <h1 style={{ margin: 0, fontFamily: t.fontHead, fontSize: Math.round(24 * u) + 2, fontWeight: 700, letterSpacing: "-0.01em" }}>
            Buenos días, Karina
          </h1>
          <p style={{ margin: "4px 0 0", color: t.textMuted, fontSize: 13 }}>
            Viernes 12 de junio de 2026 · Íbericos MTY, S.A. de C.V.
          </p>
        </div>
        <UIButton t={t} r={r} kind="ghost">Exportar</UIButton>
        <UIButton t={t} r={r} onClick={() => onNav("Ventas", { abrirNueva: true })}>+ Nueva venta</UIButton>
      </div>

      {/* KPIs */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: gap }}>
        {kpis.map((k) => (
          <UICard key={k.label} t={t} r={r} pad={Math.round(18 * u) + "px " + Math.round(20 * u) + "px"}>
            <div style={{ fontSize: 12.5, color: t.textMuted, fontWeight: 550 }}>{k.label}</div>
            <div style={{ ...numStyle, fontSize: Math.round(24 * u) + 2, fontWeight: 700, margin: "6px 0 10px", letterSpacing: "-0.01em" }}>
              {k.value}
            </div>
            <UIBadge t={t} r={r} tone={k.badge.tone}>{k.badge.text}</UIBadge>
          </UICard>
        ))}
      </div>

      {/* Gráfica + por vencer */}
      <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr", gap: gap }}>
        <UICard t={t} r={r} pad={Math.round(20 * u) + "px"}>
          <div style={{ display: "flex", alignItems: "baseline", gap: 12, marginBottom: Math.round(16 * u) }}>
            <div style={{ flex: 1 }}>
              <div style={{ fontFamily: t.fontHead, fontWeight: 650, fontSize: 15 }}>Ventas vs. egresos</div>
              <div style={{ fontSize: 12, color: t.textFaint }}>Últimos 6 meses · miles MXN</div>
            </div>
            <div style={{ display: "flex", gap: 14, fontSize: 12, color: t.textMuted }}>
              <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <span style={{ width: 9, height: 9, borderRadius: 3, background: t.chartA }}></span>Ventas
              </span>
              <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <span style={{ width: 9, height: 9, borderRadius: 3, background: t.chartB }}></span>Egresos
              </span>
            </div>
          </div>
          <div style={{ display: "flex", alignItems: "flex-end", gap: 0, height: chartH, borderBottom: "1px solid " + t.border }}>
            {meses.map((m, i) => (
              <div key={m} style={{ flex: 1, display: "flex", alignItems: "flex-end", justifyContent: "center", gap: 5, height: "100%" }}>
                <div style={{ width: 22, height: Math.round((ventas[i] / maxV) * chartH), background: t.chartA, borderRadius: r(4) + "px " + r(4) + "px 0 0" }}></div>
                <div style={{ width: 22, height: Math.round((egresos[i] / maxV) * chartH), background: t.chartB, borderRadius: r(4) + "px " + r(4) + "px 0 0" }}></div>
              </div>
            ))}
          </div>
          <div style={{ display: "flex", marginTop: 8 }}>
            {meses.map((m) => (
              <div key={m} style={{ flex: 1, textAlign: "center", fontSize: 11.5, color: t.textFaint }}>{m}</div>
            ))}
          </div>
        </UICard>

        <UICard t={t} r={r} pad={Math.round(20 * u) + "px"} style={{ display: "flex", flexDirection: "column" }}>
          <div style={{ fontFamily: t.fontHead, fontWeight: 650, fontSize: 15, marginBottom: 4 }}>Facturas por vencer</div>
          <div style={{ fontSize: 12, color: t.textFaint, marginBottom: Math.round(12 * u) }}>Cuentas por cobrar</div>
          <div style={{ display: "flex", flexDirection: "column", flex: 1, justifyContent: "space-between", gap: 6 }}>
            {porVencer.map((f) => (
              <div key={f.folio} style={{ display: "flex", alignItems: "center", gap: 10, padding: Math.round(6 * u) + "px 0" }}>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontWeight: 600, fontSize: 13, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{f.cliente}</div>
                  <div style={{ fontSize: 11.5, color: t.textFaint }}>{f.folio}</div>
                </div>
                <div style={{ textAlign: "right" }}>
                  <div style={{ ...numStyle, fontWeight: 650, fontSize: 13 }}>{fmtMXN(f.monto)}</div>
                  <div style={{ fontSize: 11, color: f.tone === "negative" ? t.negative : f.tone === "warn" ? t.warn : t.textFaint, fontWeight: 600 }}>
                    {f.nota}
                  </div>
                </div>
              </div>
            ))}
          </div>
          <div
            onClick={() => onNav("Ventas")}
            style={{ marginTop: Math.round(10 * u), fontSize: 12.5, fontWeight: 650, color: t.primary, cursor: "pointer" }}
          >
            Ver cuentas por cobrar →
          </div>
        </UICard>
      </div>

      {/* Tabla */}
      <UICard t={t} r={r} pad={"0"} style={{ overflow: "hidden" }}>
        <div style={{ display: "flex", alignItems: "center", padding: Math.round(16 * u) + "px " + Math.round(20 * u) + "px " + Math.round(10 * u) + "px" }}>
          <div style={{ fontFamily: t.fontHead, fontWeight: 650, fontSize: 15, flex: 1 }}>Movimientos recientes</div>
          <div onClick={() => onNav("Ventas")} style={{ fontSize: 12.5, fontWeight: 650, color: t.primary, cursor: "pointer" }}>
            Ver todos →
          </div>
        </div>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
          <thead>
            <tr>
              {["Folio", "Cliente", "Concepto", "Fecha", "Monto", "Estatus"].map((h, i) => (
                <th key={h} style={uiThStyle(t, u, i, [4])}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {movs.map((m) => (
              <tr key={m.folio} style={{ borderBottom: "1px solid " + t.border }}>
                <td style={{ ...uiTdStyle(t, u), ...numStyle, color: t.textMuted, fontSize: 12.5 }}>{m.folio}</td>
                <td style={{ ...uiTdStyle(t, u), fontWeight: 600 }}>{m.cliente}</td>
                <td style={{ ...uiTdStyle(t, u), color: t.textMuted }}>{m.concepto}</td>
                <td style={{ ...uiTdStyle(t, u), color: t.textMuted }}>{m.fecha}</td>
                <td style={{ ...uiTdStyle(t, u), ...numStyle, textAlign: "right", fontWeight: 650, color: m.monto < 0 ? t.negative : t.text }}>
                  {m.monto < 0 ? "−" + fmtMXN(Math.abs(m.monto)) : fmtMXN(m.monto)}
                </td>
                <td style={uiTdStyle(t, u)}>
                  <UIBadge t={t} r={r} tone={m.tone}>{m.estatus}</UIBadge>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </UICard>
    </div>
  );
}

window.InicioScreen = InicioScreen;
