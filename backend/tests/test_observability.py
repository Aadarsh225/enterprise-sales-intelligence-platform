"""Day 25: request ids, access logging, structured logs and monitoring metrics."""
import json
import logging
import re
import sys

import pytest
from fastapi.testclient import TestClient

from app.core import logging as app_logging
from app.core.config import settings
from app.core.observability import UNMATCHED_ROUTE, metrics, resolve_request_id, route_template
from app.main import app

API = "/api/v1"
MISSING_ID = "00000000-0000-4000-8000-000000000999"
TEST_ROUTE_PREFIX = "/__test_observability__"

client = TestClient(app)


@pytest.fixture(autouse=True)
def fresh_metrics():
    metrics.reset()
    yield
    metrics.reset()


@pytest.fixture
def crash_route():
    def endpoint():
        raise RuntimeError("database password is hunter2")

    app.add_api_route(f"{TEST_ROUTE_PREFIX}/crash", endpoint, methods=["GET"])
    route = app.router.routes[-1]
    yield f"{TEST_ROUTE_PREFIX}/crash"
    app.router.routes.remove(route)


def access_records(caplog):
    return [r for r in caplog.records if r.name == "nexasales.access"]


def route_entry(method: str, route: str) -> dict | None:
    for entry in metrics.snapshot()["routes"]:
        if entry["method"] == method and entry["route"] == route:
            return entry
    return None


# --------------------------------------------------------------------------- #
# Request ids
# --------------------------------------------------------------------------- #

def test_every_response_gets_a_generated_request_id():
    first = client.get(f"{API}/health")
    second = client.get(f"{API}/health")

    assert re.fullmatch(r"[0-9a-f]{32}", first.headers["x-request-id"])
    assert first.headers["x-request-id"] != second.headers["x-request-id"]


def test_a_safe_incoming_request_id_is_echoed():
    response = client.get(f"{API}/health", headers={"X-Request-ID": "gateway-abc.123_X"})

    assert response.headers["x-request-id"] == "gateway-abc.123_X"


@pytest.mark.parametrize("incoming", ["has space", "a" * 65, "semi;colon", "<script>", ""])
def test_an_unsafe_incoming_request_id_is_replaced(incoming):
    assert re.fullmatch(r"[0-9a-f]{32}", resolve_request_id(incoming))


def test_error_responses_also_carry_a_request_id(admin_headers):
    assert "x-request-id" in client.get(f"{API}/customers").headers  # 401
    assert "x-request-id" in client.get(f"{API}/customers/{MISSING_ID}", headers=admin_headers).headers  # 404
    assert "x-request-id" in client.get("/no-such-page").headers  # unmatched 404


def test_log_records_written_during_a_request_carry_its_id(caplog):
    caplog.set_level(logging.DEBUG)

    client.get(f"{API}/health", headers={"X-Request-ID": "trace-me-1"})

    stamped = [r for r in caplog.records if getattr(r, "request_id", None) == "trace-me-1"]
    assert stamped, "no record carried the request id"
    # Outside a request the id is reset.
    assert app_logging.request_id_var.get() == "-"


# --------------------------------------------------------------------------- #
# Access log
# --------------------------------------------------------------------------- #

def test_access_log_records_method_route_status_and_duration(caplog, admin_headers):
    caplog.set_level(logging.INFO)

    client.get(f"{API}/customers/{MISSING_ID}", headers=admin_headers)

    record = access_records(caplog)[-1]
    assert record.method == "GET"
    assert record.path == f"{API}/customers/{MISSING_ID}"
    assert record.route == f"{API}/customers/{{customer_id}}"
    assert record.status == 404
    assert record.duration_ms >= 0
    assert record.levelno == logging.WARNING


def test_access_log_never_contains_query_strings_or_credentials(caplog, admin_headers):
    caplog.set_level(logging.DEBUG)

    client.get(f"{API}/customers?search=private-search-term", headers=admin_headers)

    # The test client's own httpx logger prints full URLs; only the server's
    # loggers matter here.
    ours = [r for r in caplog.records if r.name.startswith(("nexasales", "uvicorn", "app"))]
    assert ours
    text = " ".join(r.getMessage() + str(vars(r)) for r in ours)
    assert "private-search-term" not in text
    token = admin_headers["Authorization"].split()[1]
    assert token not in text


def test_health_probes_are_logged_at_debug_only(caplog):
    caplog.set_level(logging.DEBUG)

    client.get(f"{API}/health")

    assert access_records(caplog)[-1].levelno == logging.DEBUG


def test_unhandled_errors_are_logged_by_class_without_their_message(caplog, crash_route):
    caplog.set_level(logging.INFO)
    crash_client = TestClient(app, raise_server_exceptions=False)

    response = crash_client.get(crash_route)

    assert response.status_code == 500
    assert response.text == "Internal Server Error"  # existing contract unchanged
    record = access_records(caplog)[-1]
    assert record.status == 500
    assert record.error == "RuntimeError"
    assert record.levelno == logging.ERROR
    assert "hunter2" not in record.getMessage()
    assert route_entry("GET", crash_route)["server_errors"] == 1


# --------------------------------------------------------------------------- #
# Metrics
# --------------------------------------------------------------------------- #

def test_metrics_group_requests_by_route_template(admin_headers):
    client.get(f"{API}/customers/{MISSING_ID}", headers=admin_headers)
    client.get(f"{API}/customers/00000000-0000-4000-8000-000000000998", headers=admin_headers)
    client.get("/no-such-page")
    client.get("/also-missing")

    entry = route_entry("GET", f"{API}/customers/{{customer_id}}")
    assert entry["count"] == 2
    assert entry["client_errors"] == 2
    assert entry["server_errors"] == 0
    assert entry["max_ms"] >= entry["avg_ms"] >= 0
    assert route_entry("GET", UNMATCHED_ROUTE)["count"] == 2


@pytest.mark.parametrize(
    "route, path, expected",
    [
        ("/customers/{customer_id}", "/api/v1/customers/abc", "/api/v1/customers/{customer_id}"),
        ("/health", "/api/v1/health", "/api/v1/health"),
        ("/", "/", "/"),
        ("/items/", "/api/v1/items/", "/api/v1/items/"),
        (None, "/whatever", UNMATCHED_ROUTE),
    ],
)
def test_route_template(route, path, expected):
    scope = {"path": path}
    if route is not None:
        scope["route"] = type("R", (), {"path": route})()

    assert route_template(scope) == expected


def test_metrics_snapshot_totals():
    client.get(f"{API}/health")
    client.get(f"{API}/health")
    client.get(f"{API}/customers")  # 401

    snap = metrics.snapshot()
    assert snap["requests_total"] == 3
    assert snap["client_errors_total"] == 1
    assert snap["server_errors_total"] == 0
    assert snap["status_counts"] == {"200": 2, "401": 1}
    assert snap["routes"][0]["route"] == f"{API}/health"  # most requested first
    assert snap["uptime_seconds"] >= 0


# --------------------------------------------------------------------------- #
# Monitoring endpoint
# --------------------------------------------------------------------------- #

def test_monitoring_metrics_for_admin(admin_headers):
    client.get(f"{API}/health")

    response = client.get(f"{API}/monitoring/metrics", headers=admin_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    data = body["data"]
    assert data["service"]["name"] == settings.APP_NAME
    assert data["service"]["version"] == settings.APP_VERSION
    assert data["database"]["status"] == "connected"
    pool = data["database"]["pool"]
    assert pool["class"]
    if "overflow" in pool:
        assert pool["overflow"] >= 0  # QueuePool's raw value starts at -size
    assert data["requests"]["requests_total"] >= 1
    assert route_entry("GET", f"{API}/health")["count"] == 1
    # Nothing in the payload exposes configuration secrets.
    raw = response.text
    assert settings.JWT_SECRET_KEY not in raw
    password = settings.DB_PASSWORD.get_secret_value()
    if password:
        assert password not in raw


@pytest.mark.parametrize("role", ["MANAGER", "SALES", "ANALYST"])
def test_monitoring_metrics_is_admin_only(headers_for_role, role):
    response = client.get(f"{API}/monitoring/metrics", headers=headers_for_role(role))

    assert response.status_code == 403


def test_monitoring_metrics_requires_authentication(no_role_headers):
    assert client.get(f"{API}/monitoring/metrics").status_code == 401
    assert client.get(f"{API}/monitoring/metrics", headers=no_role_headers).status_code == 403


# --------------------------------------------------------------------------- #
# Log formatting and configuration
# --------------------------------------------------------------------------- #

def make_record(**extra) -> logging.LogRecord:
    record = logging.LogRecord("nexasales.test", logging.INFO, __file__, 1, "hello %s", ("world",), None)
    record.request_id = "req-1"
    for key, value in extra.items():
        setattr(record, key, value)
    return record


def test_json_formatter_writes_one_parseable_object():
    line = app_logging.JsonFormatter().format(make_record(method="GET", status=200, duration_ms=1.5))

    entry = json.loads(line)
    assert entry["message"] == "hello world"
    assert entry["level"] == "INFO"
    assert entry["logger"] == "nexasales.test"
    assert entry["request_id"] == "req-1"
    assert entry["method"] == "GET" and entry["status"] == 200 and entry["duration_ms"] == 1.5
    assert entry["timestamp"].endswith("Z")
    assert "\n" not in line


def test_json_formatter_only_copies_known_extra_fields():
    entry = json.loads(app_logging.JsonFormatter().format(make_record(password="hunter2", token="abc")))

    assert "password" not in entry and "token" not in entry
    assert "hunter2" not in json.dumps(entry)


def test_json_formatter_includes_exceptions():
    try:
        raise ValueError("boom")
    except ValueError:
        record = make_record()
        record.exc_info = sys.exc_info()

    entry = json.loads(app_logging.JsonFormatter().format(record))
    assert "ValueError" in entry["exception"]


@pytest.mark.parametrize("log_format, formatter", [("json", app_logging.JsonFormatter), ("text", logging.Formatter)])
def test_build_handler_uses_the_configured_format(monkeypatch, log_format, formatter):
    monkeypatch.setattr(settings, "LOG_FORMAT", log_format)

    handler = app_logging.build_handler()

    assert type(handler.formatter) is formatter
    assert any(isinstance(f, app_logging.RequestIdFilter) for f in handler.filters)


@pytest.mark.parametrize(
    "level, debug, expected",
    [("", False, logging.INFO), ("", True, logging.DEBUG), ("warning", False, logging.WARNING), ("nonsense", False, logging.INFO)],
)
def test_resolve_level(monkeypatch, level, debug, expected):
    monkeypatch.setattr(settings, "LOG_LEVEL", level)
    monkeypatch.setattr(settings, "DEBUG", debug)

    assert app_logging.resolve_level() == expected


def test_setup_logging_routes_uvicorn_through_the_app_handler():
    root = logging.getLogger()
    saved = (root.handlers[:], root.level)
    try:
        app_logging.setup_logging()

        assert logging.getLogger("uvicorn.error").propagate is True
        assert not logging.getLogger("uvicorn.error").handlers
        assert logging.getLogger("uvicorn.access").disabled is True
        assert any(isinstance(f, app_logging.RequestIdFilter) for h in root.handlers for f in h.filters)
    finally:
        root.handlers[:] = saved[0]
        root.setLevel(saved[1])
