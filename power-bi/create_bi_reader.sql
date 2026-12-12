-- Read-only login for Power BI (and other reporting tools).
--
-- The role can read the views in the bi schema and nothing else: no
-- application tables, no users, no password hashes, no audit log, and no
-- writes. The views run with their owner's rights, so the role needs no
-- access to the tables behind them.
--
-- Run once per database as a superuser (or a role with CREATEROLE that owns
-- the database), for example:
--
--     psql -U postgres -d nexasales_db -f power-bi/create_bi_reader.sql
--
-- Then set its password interactively, so it never appears in a file or in
-- your shell history:
--
--     psql -U postgres -d nexasales_db -c "\password nexasales_bi"
--
-- Safe to run again. Re-run it after downgrading and re-applying the bi
-- migration, which recreates the schema.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'nexasales_bi') THEN
        CREATE ROLE nexasales_bi LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
    END IF;
END
$$;

-- Every session of this role is read-only.
ALTER ROLE nexasales_bi SET default_transaction_read_only = on;

DO $$
BEGIN
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO nexasales_bi', current_database());
END
$$;

GRANT USAGE ON SCHEMA bi TO nexasales_bi;
GRANT SELECT ON ALL TABLES IN SCHEMA bi TO nexasales_bi;
-- Views added to bi later by the schema owner are readable too.
ALTER DEFAULT PRIVILEGES IN SCHEMA bi GRANT SELECT ON TABLES TO nexasales_bi;
