# NexaSales — PostgreSQL Setup and Operations

This guide explains how to connect the backend to PostgreSQL, build the schema
with Alembic, grant the first administrator role and run the test suite.
All commands are Windows PowerShell, run from the `backend` directory.

## 1. Configure the connection

Copy `backend/.env.example` to `backend/.env` (never commit `.env`) and set:

```text
DB_HOST=localhost
DB_PORT=5432
DB_NAME=nexasales_db
DB_USER=postgres
DB_PASSWORD=<your PostgreSQL password>
```

Alternatively set a single `DATABASE_URL`
(`postgresql+psycopg://user:password@host:5432/nexasales_db`), which takes
precedence over the `DB_*` values. With the `DB_*` form, passwords containing
`@`, `:`, `/` or `%` need no manual escaping.

Keep `DEBUG=False` outside local debugging: debug mode returns full tracebacks
to API clients.

## 2. Diagnose the connection

```powershell
.\venv\Scripts\python.exe -m app.db.check
```

The check prints the connection URL with the password masked, the server
version, whether the target database exists, which databases contain a
`users` table, the current Alembic revision and the number of tables. It
explains the most common failures (wrong password, missing database, server
not running). It never prints the password.

If the database does not exist yet, create it in psql or pgAdmin:

```sql
CREATE DATABASE nexasales_db;
```

## 3. Build the schema

```powershell
.\venv\Scripts\python.exe -m alembic upgrade head
```

The first two migrations build the base:

| Revision | Purpose |
|---|---|
| `b396d1f2782c` | Initial schema: 19 tables, constraints, indexes and `order_number_seq` |
| `ad67d5edd364` | Seeds the 4 roles, 12 permissions and their grants |

Later migrations add features. For example, `8e4a6c2d1f57` (Day 30) adds the
`refresh_tokens` table for sign-in sessions. Run the command again after
every update. Until it has run, signing in fails because the table is missing.

Useful commands:

```powershell
.\venv\Scripts\python.exe -m alembic current     # revision applied to the database
.\venv\Scripts\python.exe -m alembic check       # fails if the models and migrations differ
.\venv\Scripts\python.exe -m alembic revision --autogenerate -m "describe change"
```

If an older, manually created `users` table already exists in the database
(for example from running `01_users.sql`), `upgrade` stops with
"relation users already exists". Inspect that table first; drop it only if it
holds no data you need, then run the upgrade again.

## 4. Grant the first administrator

Registration (`POST /api/v1/auth/register`) never grants a role. After
registering, assign roles from the server:

```powershell
.\venv\Scripts\python.exe -m app.cli assign-role --email admin@example.com --role ADMIN
.\venv\Scripts\python.exe -m app.cli show-roles --email admin@example.com
.\venv\Scripts\python.exe -m app.cli revoke-role --email user@example.com --role SALES
.\venv\Scripts\python.exe -m app.cli list-roles
```

Role changes take effect on the next request; existing tokens do not need to
be reissued. Changes made with `assign-role` and `revoke-role` are recorded in
the audit log as `ROLE_ASSIGNED` and `ROLE_REVOKED`, with `via` set to `cli`.
The command refuses to remove the ADMIN role from the last active
administrator. Once an administrator exists, roles can also be managed on the
**Users** page (`/users`) of the web app.

Accounts can be created on the web app's **Create account** page (`/register`)
or with `POST /api/v1/auth/register`; either way they start with no role.

### Reset a forgotten password

```powershell
.\venv\Scripts\python.exe -m app.cli set-password --email admin@example.com
```

It asks for the new password twice (8-128 characters) without showing it.
The password is never printed or logged.

## 5. Health checks

| Endpoint | Meaning |
|---|---|
| `GET /api/v1/health` | The API process is running |
| `GET /api/v1/health/database` | `200 connected` or `503 unavailable` |

When PostgreSQL is unreachable, every database-backed endpoint returns
`503` with `{"success": false, "message": "Database is temporarily unavailable. Please try again later.", "data": null}`.

## 6. Run the tests

The tests use a **separate** database whose name must end in `_test`
(default `nexasales_test`, configurable with `TEST_DB_NAME` or
`TEST_DATABASE_URL`). They refuse to run against any other database. At the
start of a run they drop and rebuild that database's `public` schema with
`alembic upgrade head`, and they empty all data tables before each test.
The development database is never touched.

```powershell
.\venv\Scripts\python.exe -m pytest .\tests\ -v
```

The test database is created automatically if the configured user may
create databases; otherwise create it once:

```sql
CREATE DATABASE nexasales_test;
```

## 7. Connection pool settings

| Variable | Default | Purpose |
|---|---|---|
| `DB_POOL_SIZE` | 5 | Persistent connections |
| `DB_MAX_OVERFLOW` | 10 | Extra connections under load |
| `DB_POOL_TIMEOUT` | 30 | Seconds to wait for a free connection |
| `DB_POOL_RECYCLE` | 1800 | Seconds before a connection is replaced |
| `DB_CONNECT_TIMEOUT` | 5 | Seconds to wait when connecting |
| `DB_ECHO` | False | Log SQL statements (development only) |
