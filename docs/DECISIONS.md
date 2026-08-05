# Project decisions

## Railway dual-mode auth (no Supabase)

**Resolved:** 2026-08-05

`wo-validator` deploys as two Railway services sharing one Railway Postgres. Local bcrypt passwords live in `users.password_hash`. `APP_MODE=user` requires login (no Admin UI); `APP_MODE=admin` skips login and exposes Admin + create-property. Admin URL must be gated with Cloudflare Access (or equivalent). Supabase Auth and `SUPABASE_*` secrets are removed.

**Why:** Single vendor (Railway), no GoTrue dependency, clear operator vs admin surfaces.

**How to apply:** Follow [DEPLOY_RAILWAY.md](DEPLOY_RAILWAY.md). Do not reintroduce Supabase Auth. Prefer `APP_MODE` over `AUTH_DISABLED`.
