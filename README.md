# OOS 2.0

ERP multi-empresa. Reescritura del OOS ERP sobre Django 5 + Django REST Framework + PostgreSQL 16 + Smart.UI Web Components.

## Arranque rápido (dev)

```powershell
.\venv\Scripts\Activate.ps1
docker compose up -d db redis
python manage.py migrate
python manage.py runserver 8001
```

App en http://localhost:8001 — PostgreSQL en `localhost:5433`, Redis en `localhost:6380`.

Ver `CLAUDE.md` para convenciones y `ROADMAP.md` para el plan de migración.
