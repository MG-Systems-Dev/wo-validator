# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Running the App

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Database Setup

Migrations are applied manually — never run automatically. Apply in order via Railway Postgres (Query UI / `psql`) or any Postgres client:

```
db/migrations/001_schema.sql
db/migrations/002_unit_movings.sql
db/migrations/003_unit_occupancy_global.sql
db/migrations/004_users.sql
db/migrations/005_property_upload_snapshot.sql
db/migrations/006_occupancy_renewal_fields.sql
db/migrations/007_user_password_hash.sql
```

Migration runner at startup is **read-only** (verifies tables exist, does not apply changes).

## Secrets Configuration

Create `.streamlit/secrets.toml` (git-ignored), or set the same keys as Railway Variables:

```toml
DATABASE_URL = "postgresql://..."
# or split DATABASE_HOST / DATABASE_USER / DATABASE_PASSWORD / DATABASE_PORT / DATABASE_NAME / DATABASE_SSLMODE

APP_MODE = "user"   # user = login required; admin = no login (admin service only)
```

Streamlit secrets take precedence over environment variables by design — prevents shell `export` from overriding deployed config.

Deploy checklist: [docs/DEPLOY_RAILWAY.md](docs/DEPLOY_RAILWAY.md).

## Architecture

Five strict layers. Cross-layer calls are only allowed downward:

```
UI (ui/)              → Streamlit pages and auth
Services (services/)  → Business logic, file parsing, report building
Domain (domain/)      → Pure functions only — no I/O, no DB calls
Repositories (db/repository/) → Raw parameterized SQL, RealDictCursor
Database (db/)        → Thread-local psycopg2 (safe for Streamlit workers)
```

### Key Design Rules

- **No ORM** — raw parameterized SQL throughout
- **Thread-local DB connection** — `db/connection.py` uses `threading.local()` because Streamlit spawns multiple worker threads
- **Railway Postgres** — both `wo-app` and `wo-admin` share one `DATABASE_URL`
- **All data is property-scoped** — `property_id` is always a scope key; same unit code can exist in different properties
- **Transactions for multi-write operations** — use `with transaction():` to wrap related inserts/upserts

### Domain Layer (`domain/unit_identity.py`)

Pure functions for unit code handling — safe to unit-test with no mocking:
- `normalize_unit_code(raw)` → strips whitespace, removes "Unit " prefix, uppercases
- `parse_unit_parts(unit_code)` → extracts `{phase_code, building_code, unit_number}`
- `compose_identity_key(property_id, unit_norm)` → deduplication key

### Occupancy Ingestion Pattern

`occupancy_service.ingest()` accepts normalized `[{unit_number, move_in_date}]` records. Parsers (e.g., `parsers/resident_activity_parser.py`) transform source formats into this shape. Adding a new data source = add a parser; no service or repository changes needed.

### Move-in data vs moving log vs SR preview

- **`unit_occupancy_global`** — Property-scoped move-in dates (Resident Activity / `occupancy_service.ingest`). Drives WO classification and the **Move-In Data** preview tables on the Work Order Validator page.
- **`unit_movings`** — Global append-only log (`unit_number` + `moving_date`) from historical/pending movings-style imports. It is **not** the source for the Move-In Data tables.
- **Classified SR preview** — After **Generate Report**, `work_order_validator_service.rows_for_preview()` populates `st.session_state["wo_preview_rows"]` for the Service Requests / Download Reports tables. Session-only; not stored in the database.

### Work Order Classification Logic (`services/work_order_validator_service.py`)

- **Make Ready** if: category/issue text (“make ready” / “inspection and make ready”), **or** move-in window **−14…+15** days, **or** (unit has an anchor from strict window) **−14…+30** days, **or** assignee on the make-ready technician allowlist (last).
- Non–Make Ready: **unit-pattern** `Location` → **Service Technician**; **Pool/Grounds/Exterior** → **Service Tech – Common Area** (+ venue); any other **non-unit** `Location` → **Service Tech – Amenities** (+ venue, default fallback).
- East/West Active SR workbooks include **Amenities** and **Common Area** `raw_dump` sheets (property-wide, prefix match on classification).

### Report Building (`services/report_operations/active_sr_report.py`)

Declarative pipeline using `FilterParams`, `SheetDef`, `ReportConfig` dataclasses. No hardcoded sheet logic — all layout is data-driven. File is 904 lines; if modifying, be aware it could be split into a filter engine + layout engine.

### Authentication (`ui/auth.py` + `services/auth_service.py`)

Local bcrypt passwords in `users.password_hash`. Dual Railway services via `APP_MODE`:

- **`APP_MODE=user`** — login required; no Admin nav / create-property; property scoping via `user_properties`
- **`APP_MODE=admin`** — no login; full admin UI; **must** gate URL with Cloudflare Access
- **First run** (user mode, empty `users`) — "Create First Admin" form
- **Admin page** (`ui/screens/admin_page.py`) — create users, assign properties, deactivate accounts (admin service only)
- Legacy `AUTH_DISABLED=true` maps to `APP_MODE=admin`

## Files to Watch

`services/report_operations/active_sr_report.py` is 904 lines — changes here carry high blast radius. Read it fully before modifying.
