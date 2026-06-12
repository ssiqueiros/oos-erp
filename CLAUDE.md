# OOS 2.0 — Proyecto

Reescritura del **OOS ERP** (producto propio, multi-cliente) sobre el stack moderno validado en el proyecto HEB. El sistema legado (PHP + jqWidgets + MySQL, en `C:\xampp\htdocs\demo` y `demoServices`) queda **congelado**: solo mantenimiento para IDEXA hasta su cutover.

## Idioma

- **Comunicación con la usuaria**: Español (es-MX), trato en femenino (Salma)
- **Código**: Inglés en identificadores técnicos; nombres de dominio en español (`Empresa`, `Sucursal`, `Cliente`) siguiendo el patrón HEB
- **UI**: español de México estricto, acentos correctos (módulo, código, número, también, según, etc.)
- **Documentación**: español de México

---

## Decisiones fundacionales (2026-06-11)

1. **PostgreSQL nuevo con esquema limpio.** NO se comparte la BD MySQL `demo_`. Clientes nuevos entran directo a OOS 2.0; clientes actuales se migran con scripts ETL (MySQL → PostgreSQL) cuando contraten el upgrade. Motivo: capacidades de IA (pgvector, JSONB, FTS en español) y no encadenar el producto al esquema legado.
2. **Strangler por cliente, no por módulo.** Un cliente vive completo en el sistema viejo o completo en el nuevo. IDEXA permanece en PHP hasta que OOS 2.0 cubra Falcon/Órdenes de Trabajo; entonces se planea su cutover con ETL.
3. **Multi-empresa / multi-sucursal.** A diferencia de HEB (mono-tenant), OOS es un producto para varios clientes: los modelos `Empresa` y `Sucursal` son centrales. Toda query de datos de negocio filtra por la empresa (y sucursales) del usuario actual.
4. **El legado es la especificación, no el código a portar.** Las reglas de negocio se extraen leyendo los Services PHP, pero el código Django se escribe idiomático desde cero (modelos con constraints reales, serializers DRF, sin portar SQL crudo).

---

## Arquitectura general

Sistema Django monolítico con frontend server-rendered + Web Components (espejo de HEB).

```
OOS 2.0
    ↓
Browser (HTML + Smart.UI WC + JS vanilla)
    ↓ fetch(JSON) + CSRF
Django (templates + DRF API)
    ↓
PostgreSQL 16
    ↑
Celery + Redis (tareas async: timbrado CFDI, emails, reportes pesados)
```

### Carpetas del repo

```
Oos/
├── manage.py
├── config/                    # proyecto Django (settings split: base/dev/prod/test)
├── apps/
│   ├── accounts/              # Usuario custom (creado desde el arranque)
│   ├── seguridad/             # RBAC granular (espejo de SEG_* legado)  [Fase 1]
│   ├── generales/             # Empresa, Sucursal, catálogos generales   [Fase 1]
│   ├── dashboard/             # vista resumen                            [Fase 1]
│   ├── soporte/               # tickets (PILOTO de migración)            [Fase 2]
│   └── ...                    # un app Django por módulo del ERP
├── templates/                 # base.html + partials + por módulo
├── static/
│   ├── smart-ui/              # assets Smart.UI (gitignored, se restauran a mano)
│   ├── css/                   # oos-theme.css (tokens OOS) + oos-components.css
│   └── js/                    # api.js, shell.js, screens/*.js
├── scripts/                   # ETL MySQL→PostgreSQL y utilidades
├── docs/                      # documentación versionada (ER, ADRs, manuales)
├── ROADMAP.md                 # plan de migración por fases
└── CLAUDE.md                  # este archivo
```

## Stack obligatorio

- **Backend**: Django 5 + Django REST Framework
- **Base de datos**: PostgreSQL 16 (Docker, puerto host **5433**)
- **Frontend**: Smart.UI Web Components + HTML + JavaScript **vanilla**
- **Async**: Celery + Redis (Docker, puerto host **6380**)
- **Empaquetado**: `pip-tools` (`requirements.in` → `requirements.txt`)
- **Estilo**: `black`, `isort`, `ruff`, `mypy` con pre-commit
- **Contenedores**: Docker Compose (puertos corridos +1 respecto a HEB para coexistir: web dev en **8001**)

## Stack prohibido

- ❌ React, Vue, Svelte, Alpine, htmx, Lit, ningún framework JS
- ❌ Tailwind, Bootstrap, Bulma, Material UI, ningún CSS framework
- ❌ Webpack/Vite/Parcel
- ❌ Otro motor de BD para el sistema nuevo (MySQL solo se lee desde los scripts ETL)
- ❌ jQuery y jqWidgets (son del legado; no se portan)

---

## Entorno de desarrollo local

Todo el trabajo en el repo se hace con **venv activo**, no con el Python global.

```powershell
.\venv\Scripts\Activate.ps1          # cada terminal nueva
docker compose up -d db redis        # PostgreSQL (5433) y Redis (6380)
python manage.py runserver 8001      # dev server en http://localhost:8001
python manage.py migrate             # aplicar migraciones
pytest                               # correr tests
pre-commit run --all-files           # validar todo
```

### Reglas

- ❌ **Nunca** `pip install` global. Deps nuevas van a `requirements.in` o `requirements-dev.in` y se recompila con `pip-compile`.
- ❌ **Nunca** commitear `requirements.txt` desactualizado.
- ✅ `venv/` está gitignored.
- ✅ Pre-commit (`gitleaks`, `ruff`, `black`, `isort`, etc.) corre en cada commit. **No usar `--no-verify`**.

---

## El sistema legado como referencia

| Qué buscar | Dónde |
|---|---|
| Reglas de negocio de un módulo | `C:\xampp\htdocs\demoServices\Services\[Modulo]\*.php` |
| Operaciones/endpoints existentes | `C:\xampp\htdocs\demoServices\Controller\[Modulo]\*.php` (switch `operationName`) |
| Pantallas y flujo de UI | `C:\xampp\htdocs\demo\html\[Modulo]\*.php` |
| Esquema de datos legado | BD MySQL `demo_` (XAMPP), prefijos `crm_`, `cxc_`, `fal_`, `seg_`, etc. |
| Convenciones del legado | `C:\xampp\htdocs\demo\CLAUDE.md` |

**Proceso por módulo**: leer Services legados → extraer entidades y reglas → diseñar modelos Django limpios (con FK/constraints reales que el legado no tiene) → DRF + template + JS → script ETL para mapear tablas legadas a los modelos nuevos → tests.

### Mapa de módulos legado → apps Django

| Legado (prefijo BD) | App Django | Fase |
|---|---|---|
| Seguridad (`seg_`) | `apps.seguridad` + `apps.accounts` | 1 |
| Generales (`gen_`) | `apps.generales` | 1 |
| Soporte (`sop_`) | `apps.soporte` | 2 (piloto) |
| Falcon/Órdenes de Trabajo (`fal_`) | `apps.logistica` (renombrado a **Logística**) | 3 (cutover IDEXA) |
| CRM (`crm_`) | `apps.crm` | 4 |
| Cuentas por Cobrar (`cxc_`) | `apps.cxc` | 4 |
| Cuentas por Pagar (`cxp_`) | `apps.cxp` | 4 |
| Inventario (`inv_`) | `apps.inventario` | 4 |
| Venta (`vta_`) | `apps.venta` | 5 |
| SAT (`sat_`) | `apps.sat` | 4 (catálogos requeridos por CxC) |
| Bancos | `apps.bancos` | 5 |
| Nómina (`nom_`) | `apps.nomina` | 5 |
| Manufactura | `apps.manufactura` | 5 |

(El detalle de fases vive en `ROADMAP.md`.)

---

## Convenciones de código

Idénticas a HEB salvo lo multi-empresa:

### Python / Django

- Black + isort + ruff (configuración en `pyproject.toml`)
- Clases: `PascalCase`; funciones/métodos: `snake_case`; constantes: `UPPER_SNAKE_CASE`
- Modelos siempre con `class Meta` que incluya `verbose_name`, `verbose_name_plural`, `ordering`
- Todo modelo: campo `activo BooleanField(default=True)` para soft delete
- Todo modelo: `fecha_alta` y `fecha_modificacion` con `auto_now_add` / `auto_now`
- **Todo modelo de negocio lleva FK a `Empresa`** (y a `Sucursal` cuando aplique). Los catálogos globales (SAT) son la excepción.

### Multi-empresa (regla de oro)

```python
def get_queryset(self):
    return Pedido.objects.filter(empresa=self.request.user.empresa)
```

Toda query de datos de negocio DEBE filtrar por la empresa del usuario. Validar del lado del servidor, nunca solo ocultar UI.

### DRF

- Un `ViewSet` por modelo principal, con `ModelSerializer`
- Endpoints REST estándar, paginación 50 ítems, filtros con `django-filter`
- Validaciones en `validate_<campo>()` o `validate()` global

### Frontend

- Smart.UI Web Components; **nunca** clases de frameworks CSS
- JS vanilla con ES modules; `import { apiGet, apiPost } from '../api.js'`
- **Nunca hardcodear colores**: tokens CSS en `oos-theme.css`
- Fechas UI: `DD/MM/YYYY`; hora 24h; moneda `$ 1,234.56 MXN`

### Permisos

```python
@require_privilegio('CLIENTES_LIST', 'CONS')
def clientes_list(request):
    ...
```

Toda view nueva (salvo login/logout) DEBE tener decorador de permiso. El RBAC replica el modelo del legado (`SEG_PRIVILEGIO`/`SEG_RESPONSABILIDAD`) con la implementación de HEB como referencia.

### Tests

- `pytest-django` con `factory_boy`
- Cobertura mínima **80%** en lógica de permisos y aislamiento multi-empresa
- **Test obligatorio por módulo**: un usuario de la empresa A no puede ver/editar datos de la empresa B

---

## Reglas de seguridad

- ❌ Nunca hardcodear secrets; usar `django-environ` con `.env` (no committeado)
- ❌ Nunca `raw()`/`.extra()` con strings concatenados
- ❌ Nunca `@csrf_exempt` salvo APIs públicas justificadas
- ❌ Nunca `print()`/`console.log()` committeados
- ✅ Argon2 para passwords; permisos validados server-side; logging con `logging`

---

## ETL (migración de datos por cliente)

- Scripts en `scripts/etl/`, uno por módulo, idempotentes y re-ejecutables
- Leen MySQL `demo_` (con `mysql-connector-python` o `pymysql`, dep solo de scripts) filtrando por `IDGEN_EMPRESA` del cliente y escriben vía ORM de Django (para que corran validaciones)
- Cada script reporta conteos origen/destino y diferencias; el cutover de un cliente exige conteos cuadrados
- El legado NO se modifica nunca desde el ETL (solo lectura)

---

## Notas importantes

1. **No portar código PHP línea por línea** — extraer la regla de negocio y reescribir idiomático.
2. **Cuidar la ortografía** en todos los textos visibles al usuario. Acentos correctos siempre.
3. **Migraciones de Django**: una por feature, nombre descriptivo. `makemigrations --dry-run` antes.
4. **Decisiones reversibles las tomas tú; irreversibles** (modelo de datos publicado, stack, deploy, todo lo que afecte el cutover de IDEXA) **se consultan con Salma**.
5. **HEB es la referencia de implementación**: ante la duda de "¿cómo se hace X aquí?", mirar cómo se resolvió en `C:\Users\Salma\Proyectos\Heb` y adaptar (recordando: OOS es multi-empresa, HEB no).
6. Sin emojis decorativos en HTML/UI. Iconografía Lucide line.
