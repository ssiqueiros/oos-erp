// OOS V2.0 — Prototipo: pantalla de Ventas con filtros y modal de nueva venta.

const VENTAS_INICIALES = [
  { folio: "F-2231", cliente: "Íbericos MTY", concepto: "Venta mostrador", metodo: "PUE · Transferencia", fecha: "12 jun 2026", monto: 12480, estatus: "Timbrada", tone: "primary" },
  { folio: "F-2230", cliente: "Novasi Group", concepto: "Servicio mensual", metodo: "PPD · Por definir", fecha: "11 jun 2026", monto: 38500, estatus: "Pagada", tone: "positive" },
  { folio: "F-2229", cliente: "Distribuidora Garza", concepto: "Pedido #4471", metodo: "PPD · Por definir", fecha: "10 jun 2026", monto: 56900, estatus: "Pendiente", tone: "warn" },
  { folio: "F-2228", cliente: "Café La Cantera", concepto: "Venta mostrador", metodo: "PUE · Efectivo", fecha: "10 jun 2026", monto: 4250, estatus: "Cancelada", tone: "negative" },
  { folio: "F-2227", cliente: "Empaques del Norte", concepto: "Pedido #4468", metodo: "PUE · Transferencia", fecha: "9 jun 2026", monto: 18900, estatus: "Pagada", tone: "positive" },
  { folio: "F-2226", cliente: "Íbericos MTY", concepto: "Venta mostrador", metodo: "PUE · Tarjeta", fecha: "9 jun 2026", monto: 7340, estatus: "Pagada", tone: "positive" },
  { folio: "F-2225", cliente: "Novasi Group", concepto: "Consultoría jun", metodo: "PPD · Por definir", fecha: "8 jun 2026", monto: 22000, estatus: "Pendiente", tone: "warn" },
  { folio: "F-2224", cliente: "Dist. Garza", concepto: "Pedido #4465", metodo: "PUE · Transferencia", fecha: "6 jun 2026", monto: 31250, estatus: "Timbrada", tone: "primary" },
  { folio: "F-2223", cliente: "Café La Cantera", concepto: "Venta mostrador", metodo: "PUE · Efectivo", fecha: "5 jun 2026", monto: 3180, estatus: "Pagada", tone: "positive" },
];

const VENTAS_CLIENTES = ["Íbericos MTY", "Novasi Group", "Distribuidora Garza", "Café La Cantera", "Empaques del Norte"];
const VENTAS_METODOS = ["PUE · Transferencia", "PUE · Efectivo", "PUE · Tarjeta", "PPD · Por definir"];

function VentasScreen({ t, u, r, abrirNueva, onModalUsado }) {
  const pad = Math.round(22 * u);
  const gap = Math.round(18 * u);
  const numStyle = { fontFamily: t.fontNum, fontVariantNumeric: "tabular-nums" };

  const [filtro, setFiltro] = React.useState("Todas");
  const [rows, setRows] = React.useState(VENTAS_INICIALES);
  const [modal, setModal] = React.useState(!!abrirNueva);
  const [fCliente, setFCliente] = React.useState(VENTAS_CLIENTES[0]);
  const [fConcepto, setFConcepto] = React.useState("");
  const [fMonto, setFMonto] = React.useState("");
  const [fMetodo, setFMetodo] = React.useState(VENTAS_METODOS[0]);

  React.useEffect(() => {
    if (abrirNueva && onModalUsado) onModalUsado();
  }, []);

  const filtros = ["Todas", "Timbrada", "Pagada", "Pendiente", "Cancelada"];
  const visibles = filtro === "Todas" ? rows : rows.filter((x) => x.estatus === filtro);
  const totalMes = rows.filter((x) => x.estatus !== "Cancelada").reduce((a, x) => a + x.monto, 0);
  const pendientes = rows.filter((x) => x.estatus === "Pendiente").reduce((a, x) => a + x.monto, 0);

  const guardar = () => {
    const monto = parseFloat(fMonto) || 0;
    if (!fConcepto.trim() || monto <= 0) return;
    const num = 2232 + (rows.length - VENTAS_INICIALES.length);
    setRows([
      { folio: "F-" + num, cliente: fCliente, concepto: fConcepto.trim(), metodo: fMetodo, fecha: "12 jun 2026", monto: monto, estatus: "Timbrada", tone: "primary" },
      ...rows,
    ]);
    setFConcepto("");
    setFMonto("");
    setModal(false);
    setFiltro("Todas");
  };

  return (
    <div
      data-screen-label="Ventas"
      style={{ padding: pad + "px 24px", display: "flex", flexDirection: "column", gap: gap, minHeight: "100%", boxSizing: "border-box" }}
    >
      {/* Encabezado */}
      <div style={{ display: "flex", alignItems: "flex-end", gap: 16 }}>
        <div style={{ flex: 1 }}>
          <h1 style={{ margin: 0, fontFamily: t.fontHead, fontSize: Math.round(24 * u) + 2, fontWeight: 700, letterSpacing: "-0.01em" }}>
            Ventas
          </h1>
          <p style={{ margin: "4px 0 0", color: t.textMuted, fontSize: 13 }}>
            {rows.length} facturas en junio · {fmtMXN(totalMes)} facturado · {fmtMXN(pendientes)} pendiente de cobro
          </p>
        </div>
        <UIButton t={t} r={r} kind="ghost">Exportar</UIButton>
        <UIButton t={t} r={r} onClick={() => setModal(true)}>+ Nueva venta</UIButton>
      </div>

      {/* Filtros */}
      <UIChips t={t} r={r} options={filtros} value={filtro} onChange={setFiltro} />

      {/* Tabla */}
      <UICard t={t} r={r} pad={"0"} style={{ overflow: "hidden" }}>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
          <thead>
            <tr>
              {["Folio", "Cliente", "Concepto", "Método de pago", "Fecha", "Monto", "Estatus"].map((h, i) => (
                <th key={h} style={uiThStyle(t, u, i, [5])}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {visibles.map((m) => (
              <tr key={m.folio} style={{ borderBottom: "1px solid " + t.border }}>
                <td style={{ ...uiTdStyle(t, u), ...numStyle, color: t.textMuted, fontSize: 12.5 }}>{m.folio}</td>
                <td style={{ ...uiTdStyle(t, u), fontWeight: 600 }}>{m.cliente}</td>
                <td style={{ ...uiTdStyle(t, u), color: t.textMuted }}>{m.concepto}</td>
                <td style={{ ...uiTdStyle(t, u), color: t.textMuted, fontSize: 12.5 }}>{m.metodo}</td>
                <td style={{ ...uiTdStyle(t, u), color: t.textMuted }}>{m.fecha}</td>
                <td style={{ ...uiTdStyle(t, u), ...numStyle, textAlign: "right", fontWeight: 650 }}>{fmtMXN(m.monto)}</td>
                <td style={uiTdStyle(t, u)}>
                  <UIBadge t={t} r={r} tone={m.tone}>{m.estatus}</UIBadge>
                </td>
              </tr>
            ))}
            {visibles.length === 0 && (
              <tr>
                <td colSpan="7" style={{ padding: "28px 20px", textAlign: "center", color: t.textFaint, fontSize: 13 }}>
                  No hay facturas con estatus "{filtro}".
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </UICard>

      {/* Modal nueva venta */}
      {modal && (
        <UIModal
          t={t}
          r={r}
          title="Nueva venta"
          subtitle="Se timbrará como CFDI 4.0 al guardar"
          onClose={() => setModal(false)}
          footer={
            <React.Fragment>
              <UIButton t={t} r={r} kind="ghost" onClick={() => setModal(false)}>Cancelar</UIButton>
              <UIButton t={t} r={r} onClick={guardar}>Timbrar y guardar</UIButton>
            </React.Fragment>
          }
        >
          <UIField t={t} label="Cliente">
            <UISelect t={t} r={r} value={fCliente} onChange={setFCliente} options={VENTAS_CLIENTES} />
          </UIField>
          <UIField t={t} label="Concepto">
            <UIInput t={t} r={r} value={fConcepto} onChange={setFConcepto} placeholder="Ej. Venta mostrador" />
          </UIField>
          <div style={{ display: "flex", gap: 14 }}>
            <UIField t={t} label="Monto (MXN)">
              <UIInput t={t} r={r} type="number" value={fMonto} onChange={setFMonto} placeholder="0.00" />
            </UIField>
            <UIField t={t} label="Método de pago">
              <UISelect t={t} r={r} value={fMetodo} onChange={setFMetodo} options={VENTAS_METODOS} />
            </UIField>
          </div>
        </UIModal>
      )}
    </div>
  );
}

window.VentasScreen = VentasScreen;
