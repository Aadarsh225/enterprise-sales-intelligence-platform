# Running NexaSales with Docker

Added on Day 23. One command starts PostgreSQL, the API and the web app in
containers. Docker Desktop (or another Docker engine with Compose v2) is the
only requirement: no local Python, Node.js or PostgreSQL is needed.

| Service | Image | Port on this machine |
|---|---|---|
| `db` | `postgres:18-alpine`, data in the `db-data` volume | `127.0.0.1:5433` |
| `backend` | `backend/Dockerfile` (Python 3.13, Uvicorn) | `127.0.0.1:8000` (API docs at `/docs`) |
| `frontend` | `frontend/Dockerfile` (Node 24, Next.js standalone) | `127.0.0.1:3000` |

Ports are bound to `127.0.0.1`, so other machines on the network cannot reach
them. The database uses 5433 so it does not clash with a local PostgreSQL on 5432.

## First start

```powershell
copy .env.example .env
```

Edit `.env` and fill in the two required values. Generate each with Python or
any password generator:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(24))"   # DB_PASSWORD
python -c "import secrets; print(secrets.token_urlsafe(48))"   # JWT_SECRET_KEY
```

`.env` is ignored by Git. Compose refuses to start when either value is missing.

```powershell
docker compose up --build -d
docker compose ps          # all three should become "healthy"
```

Start-up order is enforced by health checks: the database first, then the API,
which applies the Alembic migrations (`RUN_MIGRATIONS=true`), then the web app.

## First administrator

The database in the container starts empty. Register an account, then grant it a role from inside the backend container:

1. Open http://localhost:3000/register and create an account (or use **POST /api/v1/auth/register** at http://localhost:8000/docs).
2. Grant the ADMIN role:

   ```powershell
   docker compose exec backend python -m app.cli assign-role --email you@example.com --role ADMIN
   ```

3. Sign in at http://localhost:3000.

Forgot a password? Reset it from the backend container; it asks for the new
password twice without showing it:

```powershell
docker compose exec backend python -m app.cli set-password --email you@example.com
```

## Everyday commands

| Task | Command |
|---|---|
| Start / stop | `docker compose up -d` / `docker compose down` |
| Rebuild after code changes | `docker compose up --build -d` |
| Logs | `docker compose logs -f backend` (or `frontend`, `db`) |
| psql in the database | `docker compose exec db psql -U nexasales -d nexasales_db` |
| Data-quality report | `docker compose exec backend python -m scripts.data_quality_report` |
| Back up the database | `docker compose exec db pg_dump -U nexasales -d nexasales_db -f /tmp/backup.sql` then `docker compose cp db:/tmp/backup.sql .` (avoids PowerShell 5 re-encoding a `>` redirect as UTF-16) |
| Smoke test (writes test records) | `node e2e/check_docker.mjs` |

`docker compose down` keeps the data. **`docker compose down -v` deletes the
database volume and every record in it.** Use it only for a throwaway stack.

## How the images are built

- **Backend.** `python:3.13-slim` with the pinned `requirements.txt`. It runs as an unprivileged user (`nexasales`, uid 10001) and serves Uvicorn on port 8000 with `WEB_CONCURRENCY` workers (default 2). The health check calls `/api/v1/health`.
- **Frontend.** A multi-stage build: `npm ci`, then `next build` with `NEXT_OUTPUT=standalone`. The final image contains only the standalone server, static files and `public/`, and runs as the `node` user. The health check loads `/login`.
- **Configuration.** Comes only from environment variables. `.dockerignore` keeps `.env` files, virtual environments, `node_modules`, build output and tests out of the images, so no secret is ever baked in.
- **Backend address.** The web app reads `BACKEND_API_URL` when the server starts (Compose sets `http://backend:8000/api/v1`). The same image can therefore point at any backend, for example in Azure (Day 26). `NEXT_PUBLIC_API_URL` still works for local, non-Docker builds.

## Verification (Day 23)

On a throwaway stack (project `nexasales-check`, generated secrets):

- Both images built; neither contains a `.env` file; both run as non-root users.
- All three containers reached *healthy*; the migrations created the 12 `bi` views.
- `e2e/check_docker.mjs` passed 14/14 checks. These cover register, the role CLI in the container, sign in through the web app with an HttpOnly, SameSite=Strict cookie, a refused wrong password, a customer created and read back, and the analytics and insights endpoints.
- Data survived `down` and `up`; migrations re-ran without changes.
- Neither the database password nor the JWT secret appeared in any container log.
