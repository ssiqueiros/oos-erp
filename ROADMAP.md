# ROADMAP — Migración OOS ERP → OOS 2.0

Plan de fases para reescribir los 13 módulos del OOS ERP (PHP/MySQL) en el stack OOS 2.0 (Django 5 + DRF + PostgreSQL 16 + Smart.UI). Creado el 2026-06-11.

**Estrategia**: strangler por cliente. El sistema PHP queda congelado (solo mantenimiento IDEXA). Clientes nuevos entran a OOS 2.0; los actuales se migran con ETL cuando contraten el upgrade.

---

## Fase 0 — Fundación técnica ✅ (en curso)

- [x] Esqueleto del proyecto (settings split, Docker Compose, pip-tools, pre-commit)
- [x] Modelo `Usuario` custom desde el arranque
- [ ] Shell de UI: `base.html`, sidebar, topbar, `oos-theme.css` con tokens propios, `api.js`, `shell.js`
- [ ] Assets Smart.UI en `static/smart-ui/` (mismos del proyecto HEB)
- [ ] Primer commit + repo remoto

## Fase 1 — Base del sistema (Seguridad + Generales + Dashboard)

Equivale a `seg_` y `gen_` del legado. Sin esto ningún módulo de negocio puede operar.

- [ ] `apps.generales`: `Empresa`, `Sucursal`, `Parametro`, abstracts (`AuditableModel`)
- [ ] `apps.seguridad`: RBAC (`Responsabilidad`, `Programa`, `Privilegio`, `Menu`), decorador `@require_privilegio`, menú dinámico
- [ ] `apps.accounts`: login propio, asignación empresa/sucursales al usuario, recuperación de password
- [ ] `apps.dashboard`: pantalla de inicio
- [ ] Tests de aislamiento multi-empresa (obligatorios desde aquí)
- Referencia legado: `demoServices/Services/Seguridad/`, `Services/Generales/`
- Referencia implementación: apps homónimas en el proyecto HEB (adaptar a multi-empresa)

## Fase 2 — Soporte (PILOTO de migración de módulo de negocio)

El módulo más pequeño (6 vistas, 6 controllers, tablas `sop_`). Valida el proceso completo: leer legado → modelos limpios → CRUD Smart.UI → ETL → tests.

- [ ] Extraer entidades y reglas de `demoServices/Services/Soporte/`
- [ ] `apps.soporte`: modelos, API DRF, pantallas (grid + slide panel patrón HEB)
- [ ] Primer script ETL (`scripts/etl/soporte.py`) — valida el patrón ETL
- [ ] Retrospectiva del piloto: documentar el proceso repetible por módulo

## Fase 3 — Logística (antes Falcon) → cutover IDEXA

El módulo más valioso y más grande (95 vistas, 57 controllers, tablas `fal_`). Cliente real en producción. En OOS 2.0 se llama **Logística**.

- [ ] `apps.logistica` completo
- [ ] Dependencias mínimas que Falcon usa de otros módulos (detectar leyendo los Services)
- [ ] ETL completo de datos IDEXA (IDGEN_EMPRESA=56) con conteos cuadrados
- [ ] Periodo de operación en paralelo + cutover planeado con IDEXA
- [ ] Tras el cutover: el PHP queda solo como archivo histórico

## Fase 4 — Núcleo comercial

- [ ] `apps.sat` (catálogos SAT — prerrequisito de CxC/facturación)
- [ ] `apps.crm` (45 vistas)
- [ ] `apps.cxc` (clientes, facturación CFDI, 42 vistas) — incluye timbrado vía Celery
- [ ] `apps.cxp` (proveedores, 19 vistas)
- [ ] `apps.inventario` (29 vistas)

## Fase 5 — Resto del ERP

- [ ] `apps.venta` (punto de venta, 24 vistas)
- [ ] `apps.bancos` (3 vistas)
- [ ] `apps.nomina` (24 vistas)
- [ ] `apps.manufactura` (8 vistas)

## Transversales (durante todas las fases)

- Documentación ER + diccionario por módulo al cerrar cada fase
- Manual de usuario por pantalla
- Al terminar cada módulo: oferta de upgrade a clientes que lo usen

---

## Registro de decisiones

| Fecha | Decisión |
|---|---|
| 2026-06-11 | PostgreSQL nuevo con esquema limpio; NO compartir MySQL `demo_`. ETL por cliente al contratar upgrade. |
| 2026-06-11 | Soporte como módulo piloto; Falcon en Fase 3 para cutover de IDEXA. |
| 2026-06-11 | Puertos dev corridos +1 vs HEB (5433/6380/8001) para coexistencia en la máquina de desarrollo. |
| 2026-06-11 | OOS 2.0 conserva multi-empresa/multi-sucursal (no aplica regla mono-tenant de HEB). |
| 2026-06-11 | Sin prototipo de Claude Design: la identidad visual sale del CSS original del OOS legado (sb-admin.css), portada a tokens en `oos-theme.css`. |
| 2026-06-11 | El módulo de Seguridad de HEB es el estándar: se copian modelos y pantallas, agregando solo el concepto de Empresa. |
| 2026-06-11 | El módulo Falcon se renombra a **Logística** (`apps.logistica`) en OOS 2.0. |
