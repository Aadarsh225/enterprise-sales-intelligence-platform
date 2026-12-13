"""Request tracing, access logging and in-process metrics.

RequestContextMiddleware wraps every HTTP request:

* gives it an id - the caller's ``X-Request-ID`` when it is a safe token,
  otherwise a new one - returned in the ``X-Request-ID`` response header and
  attached to every log record written while the request is handled;
* logs one access line: method, path, route, status and duration. Query
  strings are never logged (they can hold search terms and other personal
  data), and neither are headers or bodies;
* records the request in ``metrics``, keyed by route template
  (``/api/v1/customers/{customer_id}``), so the number of series stays
  bounded whatever URLs clients send.

Metrics live in process memory: they reset on restart, and with several
Uvicorn workers each worker reports its own numbers (``pid`` tells them apart).
"""
import logging
import os
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.core.logging import request_id_var

access_logger = logging.getLogger("nexasales.access")

REQUEST_ID_HEADER = "x-request-id"
_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
UNMATCHED_ROUTE = "<unmatched>"
# Probes poll these constantly; their access lines are logged at DEBUG.
QUIET_PATH_SUFFIXES = ("/health", "/health/database")


def resolve_request_id(incoming: str | None) -> str:
    if incoming and _SAFE_REQUEST_ID.match(incoming):
        return incoming
    return uuid.uuid4().hex


@dataclass
class RouteStats:
    count: int = 0
    client_errors: int = 0
    server_errors: int = 0
    total_ms: float = 0.0
    max_ms: float = 0.0


@dataclass
class Metrics:
    started_at: float = field(default_factory=time.time)
    _routes: dict[tuple[str, str], RouteStats] = field(default_factory=dict)
    _status: dict[int, int] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def record(self, method: str, route: str, status: int, duration_ms: float) -> None:
        with self._lock:
            stats = self._routes.setdefault((method, route), RouteStats())
            stats.count += 1
            stats.total_ms += duration_ms
            stats.max_ms = max(stats.max_ms, duration_ms)
            if 400 <= status < 500:
                stats.client_errors += 1
            elif status >= 500:
                stats.server_errors += 1
            self._status[status] = self._status.get(status, 0) + 1

    def reset(self) -> None:
        with self._lock:
            self._routes.clear()
            self._status.clear()
            self.started_at = time.time()

    def snapshot(self) -> dict:
        with self._lock:
            routes = [
                {
                    "method": method,
                    "route": route,
                    "count": s.count,
                    "client_errors": s.client_errors,
                    "server_errors": s.server_errors,
                    "avg_ms": round(s.total_ms / s.count, 2),
                    "max_ms": round(s.max_ms, 2),
                }
                for (method, route), s in self._routes.items()
            ]
            status_counts = dict(self._status)
            started_at = self.started_at

        routes.sort(key=lambda r: (-r["count"], r["route"], r["method"]))
        total = sum(status_counts.values())
        return {
            "pid": os.getpid(),
            "started_at": datetime.fromtimestamp(started_at, tz=timezone.utc).isoformat(),
            "uptime_seconds": round(time.time() - started_at, 1),
            "requests_total": total,
            "client_errors_total": sum(n for code, n in status_counts.items() if 400 <= code < 500),
            "server_errors_total": sum(n for code, n in status_counts.items() if code >= 500),
            "status_counts": {str(code): n for code, n in sorted(status_counts.items())},
            "routes": routes,
        }


metrics = Metrics()


def route_template(scope) -> str:
    """The matched route's full template, e.g. /api/v1/customers/{customer_id}.

    Routers included with a prefix keep only their own path on the route
    (/customers/{customer_id}); the prefix is the part of the request path
    before the segments that route matched.
    """
    route_path = getattr(scope.get("route"), "path", None)
    if not route_path:
        return UNMATCHED_ROUTE
    route_parts = [part for part in route_path.split("/") if part]
    path_parts = [part for part in scope.get("path", "").split("/") if part]
    prefix = path_parts[: max(len(path_parts) - len(route_parts), 0)]
    template = "/" + "/".join(prefix + route_parts)
    if route_path.endswith("/") and template != "/":
        template += "/"
    return template


def _client_ip(scope) -> str | None:
    client = scope.get("client")
    return client[0] if client else None


class RequestContextMiddleware:
    """Pure ASGI middleware, so it adds no per-request task or body copy."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = None
        for name, value in scope.get("headers", []):
            if name == b"x-request-id":
                incoming = value.decode("latin-1")
                break
        request_id = resolve_request_id(incoming)
        # Also kept on request.state for handlers and exception handlers.
        scope.setdefault("state", {})["request_id"] = request_id
        token = request_id_var.set(request_id)

        status_holder = {"status": 500}
        started = time.perf_counter()

        async def send_with_id(message):
            if message["type"] == "http.response.start":
                status_holder["status"] = message["status"]
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", request_id.encode("latin-1")))
                message = {**message, "headers": headers}
            await send(message)

        error: BaseException | None = None
        try:
            await self.app(scope, receive, send_with_id)
        except BaseException as exc:  # recorded as a 500, then re-raised
            error = exc
            status_holder["status"] = 500
            raise
        finally:
            duration_ms = (time.perf_counter() - started) * 1000
            route = route_template(scope)
            method = scope.get("method", "-")
            status = status_holder["status"]
            metrics.record(method, route, status, duration_ms)
            self._log(scope, method, route, status, duration_ms, error)
            request_id_var.reset(token)

    @staticmethod
    def _log(scope, method, route, status, duration_ms, error):
        path = scope.get("path", "")
        extra = {
            "method": method,
            "path": path,
            "route": route,
            "status": status,
            "duration_ms": round(duration_ms, 2),
            "client_ip": _client_ip(scope),
        }
        if error is not None:
            # Only the exception class: messages can contain data or secrets.
            # The full traceback is still written by the server error handler.
            extra["error"] = type(error).__name__
            level = logging.ERROR
        elif status >= 500:
            level = logging.ERROR
        elif status >= 400:
            level = logging.WARNING
        elif path.endswith(QUIET_PATH_SUFFIXES):
            level = logging.DEBUG
        else:
            level = logging.INFO
        access_logger.log(
            level, "%s %s -> %s in %.1fms", method, path, status, duration_ms, extra=extra
        )
