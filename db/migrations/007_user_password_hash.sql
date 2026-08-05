-- Migration 007: Local password hashes for app-managed auth (Railway / any Postgres).
-- Replaces Supabase Auth — bcrypt hashes live in public.users.
-- Idempotent — safe to re-run.

BEGIN;

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS password_hash TEXT;

COMMENT ON COLUMN users.password_hash IS
    'bcrypt hash of the user password. Managed by the app (services/auth_service.py). '
    'NULL only for legacy rows created before local auth; those cannot sign in until reset.';

COMMIT;
