# CI/CD

NexaSales uses two GitHub Actions workflows in `.github/workflows/`.

| Workflow | File | Runs on | What it does |
|---|---|---|---|
| CI | `ci.yml` | Every push to `main`, every pull request, manual dispatch | Tests the backend, checks and builds the frontend, then runs the Docker stack smoke test |
| Publish images | `publish.yml` | After a successful CI run for a push to `main` | Builds and pushes both Docker images to GitHub Container Registry |

Neither workflow needs a stored repository secret. Dependabot (`.github/dependabot.yml`) opens weekly update pull requests for pip, npm, GitHub Actions and the Docker base images; each one runs CI.

## CI (`ci.yml`)

Four jobs:

1. **Backend tests**
   - Starts a throwaway PostgreSQL 18 service container.
   - Installs `backend/requirements.txt` with Python 3.13.
   - Generates a fresh JWT secret, masked in the logs.
   - Runs `python -m pytest -q`. The test suite creates and migrates its own `nexasales_test` database.
2. **Frontend checks**
   - `npm ci`.
   - `npx next typegen`.
   - `npx tsc --noEmit`.
   - `npx eslint .`.
   - `npm run build`.

   `next typegen` is needed because `next-env.d.ts` and `.next/types` are generated files and are gitignored. A fresh checkout doesn't have them, so `tsc` fails without this step.
3. **Dependency audit**
   - `pip-audit -r backend/requirements.txt` (pip-audit is installed for this job only).
   - `npm audit --audit-level=high` on the frontend lockfile.
   - Fails on a known vulnerability.
4. **Docker stack smoke test** (runs only if the backend and frontend jobs pass)
   - Writes a throwaway `.env` with random, masked secrets.
   - Runs `docker compose up --build --wait`.
   - Runs `node e2e/check_docker.mjs`.
   - Prints the container logs if anything failed.
   - Always runs `docker compose down -v` at the end.

A new push to the same branch cancels a CI run that is still in progress.

### Reproduce CI locally

```powershell
# Backend (uses your local PostgreSQL; never runs against nexasales_db)
cd backend; .\venv\Scripts\python.exe -m pytest -q

# Frontend
cd frontend; npm ci; npx next typegen; npx tsc --noEmit; npx eslint .; npm run build

# Docker (needs Docker Desktop and a root .env, see docs/docker.md)
docker compose up --build -d --wait; node e2e/check_docker.mjs; docker compose down
```

## Publish images (`publish.yml`)

**Trigger.** A `workflow_run` event fires when CI completes on `main`. The job runs only if the run's conclusion is `success` and it was triggered by a push. It checks out the exact commit CI tested (`head_sha`).

**Images published:**

| Image | Tags |
|---|---|
| `ghcr.io/<owner>/nexasales-backend` | `sha-<7 chars>`, `latest` |
| `ghcr.io/<owner>/nexasales-frontend` | `sha-<7 chars>`, `latest` |

`<owner>` is the GitHub account in lower case.

**Authentication.** The workflow logs in to GHCR with the run's own `GITHUB_TOKEN` (`packages: write`).

**Build cache.** Builds use the GitHub Actions cache, one scope per component.

**Contents.** The images contain no configuration or secrets. Everything is supplied at run time through environment variables (see [docker.md](docker.md)).

**Pulling the images.** New GHCR packages are private by default. To pull them without logging in, open the package on GitHub and use *Package settings → Change visibility*. To pull a private image, run `docker login ghcr.io` first, using a personal access token with `read:packages`.

Pin deployments to a `sha-` tag rather than `latest`, so a deploy always matches a tested commit.

## Checking a run

- Open the repository's **Actions** tab, then pick the run.
- If a step fails, expand it. Secrets are masked as `***`.
- To run CI manually: open **CI**, then use **Run workflow**.
