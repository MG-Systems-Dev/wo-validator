# Railway dual-service deploy checklist

Two services, one Postgres, same Docker image.

| Service | `APP_MODE` | Login | Public |
|---------|------------|-------|--------|
| `wo-app` | `user` | Required | Yes |
| `wo-admin` | `admin` | None | **Gate with Cloudflare Access** before sharing |

## 1. Create project + Postgres

```bash
railway login
railway init --name wo-validator   # or link an existing project
railway add --database postgres
```

## 2. Apply migrations (empty DB is fine)

Connect with Railway’s public `DATABASE_URL` (or Query tab) and run in order:

```
db/migrations/001_schema.sql
db/migrations/002_unit_movings.sql
db/migrations/003_unit_occupancy_global.sql
db/migrations/004_users.sql
db/migrations/005_property_upload_snapshot.sql
db/migrations/006_occupancy_renewal_fields.sql
db/migrations/007_user_password_hash.sql
```

Or: `python scripts/apply_sql_migration.py` per file with env pointing at Railway.

## 3. Two app services

From the same repo / Dockerfile:

1. Create service **`wo-app`**
   - Variables: `APP_MODE=user`, `DATABASE_URL=${{Postgres.DATABASE_URL}}`
2. Create service **`wo-admin`**
   - Variables: `APP_MODE=admin`, `DATABASE_URL=${{Postgres.DATABASE_URL}}`
3. Generate a public domain for each service.
4. Confirm both listen on Railway’s `$PORT` (Dockerfile already does).

## 4. Gate admin URL (required)

Put **Cloudflare Access** (or equivalent SSO / basic auth) in front of the `wo-admin` domain before sharing the link. URL secrecy alone is not enough — `APP_MODE=admin` grants full access with no app login.

## 5. Bootstrap

1. Open **admin** URL → create properties → create operator users (email/password + property assignments).
2. Operators open **user** URL → sign in.
3. Smoke: classify a WO, generate report, confirm property scoping for a non-admin user.

## 6. Retire Supabase

After smoke test passes, delete the Supabase project. No `SUPABASE_*` variables are used by this app.

## Local dual-mode check

```bash
# User mode (login)
APP_MODE=user DATABASE_URL=... streamlit run app.py

# Admin mode (no login)
APP_MODE=admin DATABASE_URL=... streamlit run app.py --server.port 8502
```

## This project (provisioned)

- Railway project: https://railway.com/project/e6ac907e-9119-4e20-8de2-188513c38783
- User app: https://wo-app-production.up.railway.app (`APP_MODE=user`)
- Admin app: https://wo-admin-production.up.railway.app (`APP_MODE=admin`)
- Postgres migrations `001`–`007` applied
- **Before sharing admin URL:** enable Cloudflare Access (or equivalent) on the admin domain
