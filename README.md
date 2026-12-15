# NexaSales: Enterprise Sales Intelligence Platform

NexaSales is a full-stack sales platform. It covers customers, the product catalogue, inventory, orders, payments, employees and sales targets. On top of that business data it adds analytics, predictive insights (forecasts, churn risk and anomalies) and Power BI reporting.

[![CI](https://github.com/Aadarsh225/enterprise-sales-intelligence-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/Aadarsh225/enterprise-sales-intelligence-platform/actions/workflows/ci.yml)

## Features

| Area | What it does |
|---|---|
| **Customers** | Business and individual customers, addresses, and order and payment history |
| **Catalogue** | Products, categories and suppliers |
| **Inventory** | Stock per location, and movements linked to orders |
| **Orders and payments** | Order lifecycle, partial payments, refunds, and balance rules |
| **Organisation** | Departments, employees, and monthly sales targets with progress |
| **Analytics** | KPIs, sales trend, status mix, top products and customers, categories, salespeople, RFM customer segments, k-means customer clusters, sales by region, cohort retention, inventory turnover, and downloadable reports |
| **Predictive insights** | Sales forecast with a backtest, churn risk per customer, and unusual days and orders |
| **Data engineering** | CSV and Excel (.xlsx) import with validation, data-quality report, and BI export |
| **Power BI** | A read-only `bi` schema of star-schema views, a connection file, and DAX measures |
| **Security** | JWT and rotating refresh tokens in HttpOnly cookies, four roles (RBAC) with an admin Users page, server-side order pricing, audit log, sign-in throttling, and security headers |
| **Operations** | Docker Compose, GitHub Actions CI/CD, structured JSON logs, request ids, and an admin System status page |

All figures come from recorded data. The platform ships with no sample or invented business numbers.

## Technology

| Layer | Stack |
|---|---|
| Web app | Next.js 16, React, TypeScript, Tailwind CSS, Recharts |
| API | Python 3.13, FastAPI, Pydantic, SQLAlchemy 2, Alembic, Argon2, PyJWT |
| Database | PostgreSQL 18 |
| Analytics and ML | SQL aggregations and pure-Python models (Holt forecasting, rhythm-based churn, robust z-score anomalies) |
| BI | Power BI Desktop over PostgreSQL views |
| Delivery | Docker, Docker Compose, GitHub Actions, GitHub Container Registry |

## Architecture

```text
Browser ──► Next.js web app (port 3000)
              │  pages + /api gateway (session cookie → Bearer token)
              ▼
            FastAPI (port 8000, /api/v1)
              │  RBAC, validation, audit, metrics
              ▼
            PostgreSQL ◄── Power BI (read-only role, bi schema)
```

The browser only talks to the web app. The JWT never reaches page JavaScript.

## Quick start (Docker)

You need Docker Desktop.

```powershell
copy .env.example .env      # then set DB_PASSWORD and JWT_SECRET_KEY
docker compose up --build -d
```

**Create the first administrator.** Create an account at http://localhost:3000/register, then run:

```powershell
docker compose exec backend python -m app.cli assign-role --email you@example.com --role ADMIN
```

Then sign in at http://localhost:3000. The full guide, including backups, is [docs/docker.md](docs/docker.md).

## Local development

You need Python 3.13, Node.js 24 and PostgreSQL.

**Backend:**

```powershell
cd backend
python -m venv venv
.\venv\Scripts\pip install -r requirements.txt
copy .env.example .env      # set DB_PASSWORD and JWT_SECRET_KEY
.\venv\Scripts\alembic upgrade head
.\venv\Scripts\uvicorn app.main:app --reload
```

**Web app:**

```powershell
cd frontend
npm ci
copy .env.example .env.local
npm run dev
```

**Roles.** New accounts have no role. Grant one with:

```powershell
python -m app.cli assign-role --email you@example.com --role ADMIN
```

The roles are ADMIN, MANAGER, SALES and ANALYST. To reset a forgotten password:

```powershell
python -m app.cli set-password --email you@example.com
```

Database details are in [docs/database-setup.md](docs/database-setup.md).

## Testing

| Suite | Command | Notes |
|---|---|---|
| Backend | `cd backend; .\venv\Scripts\python -m pytest -q` | Uses its own `nexasales_test` database, which is dropped and rebuilt on every run |
| End-to-end | `powershell -File e2e\run_all.ps1` | 23 browser and API suites on an isolated E2E database; see [e2e/README.md](e2e/README.md) |
| CI | GitHub Actions on every push and pull request | Backend tests, frontend type check, lint and build, dependency audit, and Docker stack smoke test |

## Project structure

```text
backend/          FastAPI app (app/), Alembic migrations, scripts/, tests/
frontend/         Next.js web app (app/, components/, lib/)
e2e/              End-to-end suites and helpers
power-bi/         Power BI connection file, DAX measures, read-only role
database/sql/     Reference SQL for the schema, by domain
docs/             Guides (below) and the development log
.github/          CI, image publishing and Dependabot
docker-compose.yml, .env.example
```

## Documentation

| Topic | Guide |
|---|---|
| Requirements and architecture | [requirements.md](docs/requirements.md), [architecture.md](docs/architecture.md) |
| Database | [database-design.md](docs/database-design.md), [database-setup.md](docs/database-setup.md) |
| Web app and API integration | [frontend-integration.md](docs/frontend-integration.md) |
| Data engineering | [data-engineering.md](docs/data-engineering.md) |
| Analytics and ML | [analytics.md](docs/analytics.md), [predictive-insights.md](docs/predictive-insights.md) |
| Power BI | [power-bi.md](docs/power-bi.md) |
| Docker, CI/CD, monitoring | [docker.md](docs/docker.md), [ci-cd.md](docs/ci-cd.md), [monitoring.md](docs/monitoring.md) |
| Security | [security.md](docs/security.md) |
| Day-by-day history | [development-log.md](docs/development-log.md) |

## Status

The application, analytics, BI, containers, CI/CD, monitoring and security hardening are complete and tested. Cloud deployment to Azure is the remaining step.
