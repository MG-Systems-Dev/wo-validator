# Work Order Validator

A Streamlit-powered tool for property management teams that **classifies active service requests** into actionable categories (Make Ready vs. Service Technician) and generates **manager-ready Excel reports** — all scoped per property.

Built to replace manual spreadsheet triage with a repeatable, data-driven workflow.

---

## What It Does

| Workflow | Description |
|----------|-------------|
| **Upload move-in data** | Import OneSite Resident Activity exports (`.xls` / `.xlsx`) to establish current occupancy per unit. |
| **Import unit master** | Load a CSV of unit codes with optional phase, building, floor plan, and square footage metadata. |
| **Classify work orders** | Upload an Active Service Request export — each row is automatically labeled based on move-in proximity and location. |
| **Download reports** | Generate split Excel workbooks (East / West) with per-phase breakdowns, unassigned queues, and per-tech sheets. |

### Classification Rules

| Condition | Label |
|-----------|-------|
| Category/issue mentions make-ready text, move-in **-14…+15** (or **-14…+30** when unit is anchored), or assignee allowlist | **Make Ready** |
| `Location` matches **unit pattern** (phase-building), outside make-ready | **Service Technician** |
| Non-unit `Location` with Pool / Grounds / Exterior | **Service Tech – Common Area** (+ venue) |
| Any other **non-unit** `Location` (parks, office, etc.) | **Service Tech – Amenities** (+ venue) |

---

## Tech Stack

| Layer | Technology |
|-------|------------|
| UI | [Streamlit](https://streamlit.io/) `>=1.35` |
| Host / DB | [Railway](https://railway.app/) + Railway Postgres |
| Auth | Local bcrypt passwords in `users.password_hash` |
| Driver | `psycopg2` with `RealDictCursor`, thread-local connections |
| Data | `pandas`, `openpyxl`, `xlrd` |

No ORM — raw parameterized SQL throughout.

---

## Architecture

Five strict layers; cross-layer calls are only allowed downward.

```
UI  (ui/)                → Streamlit pages, auth, file uploaders
Services  (services/)    → Business logic, parsers, report builders
Domain  (domain/)        → Pure functions (no I/O, no DB)
Repository  (db/repository/)  → Parameterized SQL queries
Database  (db/)          → Thread-local psycopg2 connections
```

```
wo-validator/
├── app.py                        # Entrypoint
├── config/settings.py            # Secrets & env resolution (APP_MODE)
├── db/
│   ├── connection.py             # Thread-local connections + transaction()
│   ├── migration_runner.py       # Read-only schema check at startup
│   ├── migrations/               # 001–007, applied manually
│   └── repository/               # property, unit, occupancy, movings, users
├── domain/
│   └── unit_identity.py          # normalize, parse, compose identity key
├── services/
│   ├── auth_service.py           # Local bcrypt auth
│   ├── occupancy_service.py
│   ├── property_service.py
│   ├── unit_service.py
│   ├── work_order_validator_service.py
│   ├── work_order_excel.py
│   ├── parsers/
│   │   └── resident_activity_parser.py
│   └── report_operations/
│       └── active_sr_report.py   # East/West ASR workbook builder
├── docs/
│   └── DEPLOY_RAILWAY.md         # Dual-service Railway checklist
└── ui/
    ├── auth.py                   # Login + APP_MODE bootstrap
    ├── units_page.py             # Unit master import
    └── screens/
        ├── admin_page.py         # User management (admin service)
        └── work_order_validator.py
```

---

## Getting Started

### Prerequisites

- Python 3.10+
- A PostgreSQL database (Railway Postgres recommended)

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure secrets

Copy the example and fill in your values:

```bash
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
```

```toml
DATABASE_URL = "postgresql://postgres:PASSWORD@HOST:5432/railway"
# or split DATABASE_HOST / DATABASE_USER / DATABASE_PASSWORD / ...

APP_MODE = "user"   # or "admin" for the open admin surface
```

On Railway, set the same keys as service Variables (preferred).

### 3. Apply database migrations

Run these **manually** in order (Railway Query UI, `psql`, or `scripts/apply_sql_migration.py`):

```
db/migrations/001_schema.sql
db/migrations/002_unit_movings.sql
db/migrations/003_unit_occupancy_global.sql
db/migrations/004_users.sql
db/migrations/005_property_upload_snapshot.sql
db/migrations/006_occupancy_renewal_fields.sql
db/migrations/007_user_password_hash.sql
```

The app verifies tables exist at startup but never applies migrations automatically.

### 4. Run the app

```bash
streamlit run app.py
```

---

## Deployment (Railway)

Designed for **two Railway services** + **one Railway Postgres**:

| Service | `APP_MODE` | Behavior |
|---------|------------|----------|
| `wo-app` | `user` | Login required; operators |
| `wo-admin` | `admin` | No login; gate with Cloudflare Access |

Full steps: [docs/DEPLOY_RAILWAY.md](docs/DEPLOY_RAILWAY.md).

Dockerfile binds to `$PORT` for Railway.

---

## Authentication

Local email/password with bcrypt hashes in `users.password_hash`. Sessions live in Streamlit `session_state` (no JWT).

| Scenario | What happens |
|----------|--------------|
| **`APP_MODE=user`** | Login required; no Admin nav / create-property |
| **`APP_MODE=admin`** | No login; Admin + create property + all pages |
| **First run** (user mode, no users) | "Create First Admin" form |
| **Regular user** | Sees only properties assigned via `user_properties` |
| Legacy **`AUTH_DISABLED=true`** | Treated as `APP_MODE=admin` |

Create operators from the **admin** service Admin page.

---

## Database Schema

| Table | Purpose |
|-------|---------|
| `property` | Top-level scope — all data is property-scoped |
| `phase` | Subdivision of a property (e.g., Phase 3, Phase 5) |
| `building` | Building within a phase |
| `unit` | Normalized unit with identity key, floor plan, sq ft |
| `unit_occupancy_global` | Current move-in date per unit — drives classification |
| `unit_movings` | Historical move-in log |
| `users` | App profile + `password_hash` (bcrypt) |
| `user_properties` | Maps users to the properties they can access |
| `property_upload_snapshot` | Persisted upload/report snapshots |

---

## License

Private repository. All rights reserved.
