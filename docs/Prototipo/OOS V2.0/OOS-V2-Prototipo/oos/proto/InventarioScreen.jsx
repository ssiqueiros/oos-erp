// OOS V2.0 — Prototipo: pantalla de Inventarios con búsqueda y filtro por categoría.

const INV_PRODUCTOS = [
  { sku: "JAM-IB-100", nombre: "Jamón ibérico de bellota 100 g", cat: "Embutidos", exist: 84, min: 30, costo: 412, precio: 689 },
  { sku: "JAM-SER-200", nombre: "Jamón serrano reserva 200 g", cat: "Embutidos", exist: 132, min: 40, costo: 188, precio: 315 },
  { sku: "CHO-IB-250", nombre: "Chorizo ibérico 250 g", cat: "Embutidos", exist: 18, min: 25, costo: 142, precio: 245 },
  { sku: "LOM-EMB-150", nombre: "Lomo embuchado 150 g", cat: "Embutidos", exist: 0, min: 15, costo: 198, precio: 339 },
  { sku: "QUE-MAN-300", nombre: "Queso manchego curado 300 g", cat: "Quesos", exist: 56, min: 20, costo: 165, precio: 289 },
  { sku: "QUE-CAB-200", nombre: "Queso de cabra al romero 200 g", cat: "Quesos", exist: 41, min: 20, costo: 98, precio: 179 },
  { sku: "ACE-OLI-500", nombre: "Aceite de oliva extra virgen 500 ml", cat: "Despensa", exist: 210, min: 50, costo: 112, precio: 198 },
  { sku: "VIN-RIO-750", nombre: "Vino tinto Rioja crianza 750 ml", cat: "Vinos", exist: 22, min: 24, costo: 245, precio: 449 },
  { sku: "VIN-ALB-750", nombre: "Albariño Rías Baixas 750 ml", cat: "Vinos", exist: 64, min: 24, costo: 230, precio: 415 },
  { sku: "CON-PIM-290", nombre: "Pimientos del piquillo 290 g", cat: "Despensa", exist: 95, min: 30, costo: 64, precio: 119 },
];

function invEstado(p) {
  if (p.exist === 0) return { texto: "Agotado", tone: "negative" };
  if (p.exist < p.min) return { texto: "Bajo stock", tone: "warn" };
  return { texto: "OK", tone: "positive" };
}

function InventarioScreen({ t, u, r }) {
  const pad = Math.round(22 * u);
  const gap = Math.round(18 * u);
  const numStyle = { fontFamily: t.fontNum, fontVariantNumeric: "tabular-nums" };

  const [cat, setCat] = React.useState("Todas");
  const [busca, setBusca] = React.useState("");

  const cats = ["Todas", "Embutidos", "Quesos", "Vinos", "Despensa"];
  const visibles = INV_PRODUCTOS.filter(
    (p) =>
      (cat === "Todas" || p.cat === cat) &&
      (busca.trim() === "" ||
        (p.nombre + " " + p.sku).toLowerCase().includes(busca.trim().toLowerCase()))
  );

  const valorTotal = INV_PRODUCTOS.reduce((a, p) => a + p.exist * p.costo, 0);
  const bajos = INV_PRODUCTOS.filter((p) => p.exist > 0 && p.exist < p.min).length;
  const agotados = INV_PRODUCTOS.filter((p) => p.exist === 0).length;

  const kpis = [
    { label: "Valor de inventario", value: fmtMXN(valorTotal), badge: { tone: "neutral", text: INV_PRODUCTOS.length + " SKUs activos" } },
    { label: "Bajo stock", value: String(bajos), badge: { tone: "warn", text: "Por debajo del mínimo" } },
    { label: "Agotados", value: String(agotados), badge: { tone: "negative", text: "Requieren resurtido" } },
  ];

  return (
    <div
      data-screen-label="Inventarios"
      style={{ padding: pad + "px 24px", display: "flex", flexDirection: "column", gap: gap, minHeight: "100%", boxSizing: "border-box" }}
    >
      {/* Encabezado */}
      <div style={{ display: "flex", alignItems: "flex-end", gap: 16 }}>
        <div style={{ flex: 1 }}>
          <h1 style={{ margin: 0, fontFamily: t.fontHead, fontSize: Math.round(24 * u) + 2, fontWeight: 700, letterSpacing: "-0.01em" }}>
            Inventarios
          </h1>
          <p style={{ margin: "4px 0 0", color: t.textMuted, fontSize: 13 }}>
            Almacén principal · Última entrada: 11 jun 2026
          </p>
        </div>
        <UIButton t={t} r={r} kind="ghost">Movimiento de almacén</UIButton>
        <UIButton t={t} r={r}>+ Nuevo producto</UIButton>
      </div>

      {/* KPIs */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: gap }}>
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

      {/* Filtros */}
      <div style={{ display: "flex", alignItems: "center", gap: 14, flexWrap: "wrap" }}>
        <div style={{ flex: "0 1 300px" }}>
          <UIInput t={t} r={r} value={busca} onChange={setBusca} placeholder="Buscar por nombre o SKU…" />
        </div>
        <UIChips t={t} r={r} options={cats} value={cat} onChange={setCat} />
      </div>

      {/* Tabla */}
      <UICard t={t} r={r} pad={"0"} style={{ overflow: "hidden" }}>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
          <thead>
            <tr>
              {["SKU", "Producto", "Categoría", "Existencia", "Mínimo", "Costo", "Precio", "Estado"].map((h, i) => (
                <th key={h} style={uiThStyle(t, u, i, [3, 4, 5, 6])}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {visibles.map((p) => {
              const e = invEstado(p);
              return (
                <tr key={p.sku} style={{ borderBottom: "1px solid " + t.border }}>
                  <td style={{ ...uiTdStyle(t, u), ...numStyle, color: t.textMuted, fontSize: 12.5 }}>{p.sku}</td>
                  <td style={{ ...uiTdStyle(t, u), fontWeight: 600 }}>{p.nombre}</td>
                  <td style={{ ...uiTdStyle(t, u), color: t.textMuted }}>{p.cat}</td>
                  <td style={{ ...uiTdStyle(t, u), ...numStyle, textAlign: "right", fontWeight: 650, color: e.tone === "negative" ? t.negative : e.tone === "warn" ? t.warn : t.text }}>
                    {p.exist}
                  </td>
                  <td style={{ ...uiTdStyle(t, u), ...numStyle, textAlign: "right", color: t.textFaint }}>{p.min}</td>
                  <td style={{ ...uiTdStyle(t, u), ...numStyle, textAlign: "right", color: t.textMuted }}>{fmtMXN(p.costo)}</td>
                  <td style={{ ...uiTdStyle(t, u), ...numStyle, textAlign: "right", fontWeight: 650 }}>{fmtMXN(p.precio)}</td>
                  <td style={uiTdStyle(t, u)}>
                    <UIBadge t={t} r={r} tone={e.tone}>{e.texto}</UIBadge>
                  </td>
                </tr>
              );
            })}
            {visibles.length === 0 && (
              <tr>
                <td colSpan="8" style={{ padding: "28px 20px", textAlign: "center", color: t.textFaint, fontSize: 13 }}>
                  Sin resultados para "{busca}".
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </UICard>
    </div>
  );
}

window.InventarioScreen = InventarioScreen;
