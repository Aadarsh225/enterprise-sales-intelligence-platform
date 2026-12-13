# Logging and monitoring

The backend writes structured logs, tags every request with an id, and keeps request metrics in memory. Administrators can read those metrics from an API endpoint and from the **System status** page.

## Logs

### Settings

| Setting | Values | Default |
|---|---|---|
| `LOG_FORMAT` | `text`: one readable line per record, for a terminal.<br>`json`: one JSON object per line, for Docker, Azure Monitor and other log collectors. | `text`; `json` in `docker-compose.yml` |
| `LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR` | `INFO`; `DEBUG` when `DEBUG=True` |

Uvicorn's own messages (startup, shutdown, errors) go through the same handler, so all output has one format. Uvicorn's access log is turned off, because the API writes its own (see below).

### Text format

```text
2026-12-13 17:13:51,869 | WARNING | nexasales.access | fb433f79c2e8469fac2bf39fafb2571f | GET /api/v1/customers -> 401 in 22.6ms
```

### JSON format

```json
{"timestamp": "2026-12-13T11:43:51.869Z", "level": "WARNING", "logger": "nexasales.access",
 "message": "GET /api/v1/customers -> 401 in 22.6ms", "request_id": "fb433f79c2e8469fac2bf39fafb2571f",
 "method": "GET", "path": "/api/v1/customers", "route": "/api/v1/customers", "status": 401,
 "duration_ms": 22.63, "client_ip": "127.0.0.1"}
```

The example is wrapped here for reading; in the log it is one line.

JSON output contains only these fields: `timestamp` (UTC), `level`, `logger`, `message`, `request_id`, `method`, `path`, `route`, `status`, `duration_ms`, `client_ip`, `error` and `exception`. Any other field attached to a record is dropped.

### Access log

The middleware (`app/core/observability.py`) writes one line per request under the logger name `nexasales.access`.

**Log level by outcome:**

| Outcome | Level |
|---|---|
| Success | `INFO` |
| 4xx | `WARNING` |
| 5xx or an unhandled exception | `ERROR` |
| Health probes (`/health`, `/health/database`) | `DEBUG`, so Docker and load-balancer checks don't fill the log |

**Never logged:**
- Query strings, because they can contain search terms and other personal data.
- Headers, so tokens and cookies stay out of the log.
- Request and response bodies.
- Exception messages. For an unhandled error, only the exception class appears in `error`; the server's error handler still writes the traceback.

Database URLs in startup messages have the password masked.

### Request ids

Every response has an `X-Request-ID` header, and every log line written while the request is handled carries the same id.

| Incoming `X-Request-ID` | Id used |
|---|---|
| Present and safe: 1–64 characters from `A–Z a–z 0–9 . _ -` | Kept, so a gateway or the frontend can trace a request end to end |
| Missing or not safe | A new 32-character hex id |

To investigate a failure, take the id from the response header or the browser's network tab, then search the logs for it.

```powershell
docker compose logs backend | Select-String "fb433f79c2e8469fac2bf39fafb2571f"
```

## Metrics

`GET /api/v1/monitoring/metrics` is open to **ADMIN** only; other roles get 403. It returns the standard envelope with three sections:

| Section | Contents |
|---|---|
| `service` | Name, version, environment (`APP_ENV`), Python version |
| `database` | `connected` or `unavailable`, plus the connection pool's `size`, `checkedin` (idle), `checkedout` (in use) and `overflow` (connections opened beyond the pool size) |
| `requests` | `pid`, `started_at`, `uptime_seconds`, `requests_total`, `client_errors_total` (4xx), `server_errors_total` (5xx), `status_counts`, and `routes` |

Each `routes` entry is keyed by method and route template, such as `/api/v1/customers/{customer_id}`, so the list stays bounded whatever URLs clients send. Each entry has `count`, `client_errors`, `server_errors`, `avg_ms` and `max_ms`. Requests that match no route are grouped as `<unmatched>`.

The metrics are kept in process memory:
- They reset when the API restarts.
- With several Uvicorn workers (`WEB_CONCURRENCY`, 2 in the Docker image), each worker counts only its own requests. Use `pid` to tell workers apart.
- For totals across workers and restarts, send the JSON logs to a collector and aggregate them there (see below).

The endpoint reads no business data.

## System status page

Administrators see **System status** (`/system`) in the sidebar. The page shows:
- API and database status;
- version and environment;
- uptime;
- request and error totals;
- the database pool;
- the 25 busiest endpoints, with average and slowest response times.

The sidebar hides the page from other roles. Opening the URL directly shows "Access restricted", because the API refuses the data.

## Health checks

| Endpoint | Use |
|---|---|
| `GET /api/v1/health` | Liveness: the process answers. Used by the Docker health check. |
| `GET /api/v1/health/database` | Readiness: returns 200 when PostgreSQL answers, 503 when it doesn't. |

Both are public and expose no details.

## Using the logs in production

- **Docker:** `docker compose logs -f backend`. Compose sets `LOG_FORMAT=json`; change it in `.env`.
- **Azure (Container Apps or App Service):** the platform collects stdout. With `LOG_FORMAT=json`, Log Analytics can parse each line. For example, server errors by route in the last hour:

  ```kusto
  ContainerAppConsoleLogs_CL
  | where TimeGenerated > ago(1h)
  | extend e = parse_json(Log_s)
  | where e.logger == "nexasales.access" and toint(e.status) >= 500
  | summarize count() by tostring(e.route)
  ```
- **Alerting:** alert on `level == "ERROR"`, and on `/api/v1/health/database` returning 503.
