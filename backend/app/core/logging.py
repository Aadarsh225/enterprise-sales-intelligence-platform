"""Application logging.

Two output formats, chosen with ``LOG_FORMAT``:

* ``text`` (default) - one readable line per record, for a terminal.
* ``json`` - one JSON object per line, for Docker, Azure Monitor or any
  log collector that parses structured logs.

Every record carries the id of the HTTP request it belongs to (``-`` outside
a request); see app.core.observability. Uvicorn's own loggers are routed
through the same handler so all output shares one format.
"""
import json
import logging
import sys
from contextvars import ContextVar
from datetime import datetime, timezone

from app.core.config import settings

# The id of the request being handled, set by RequestContextMiddleware.
request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

# Structured fields a log call may attach with ``extra={...}``. Only these
# are copied into JSON output, so an accidental extra can never leak.
EXTRA_FIELDS = ("method", "path", "route", "status", "duration_ms", "client_ip", "error")

TEXT_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(request_id)s | %(message)s"


class RequestIdFilter(logging.Filter):
    """Stamp each record with the current request id (if not already set)."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = request_id_var.get()
        return True


def _install_record_factory() -> None:
    """Stamp the request id when a record is created, so every handler (not
    only ours) sees it. Installed once; repeated calls are no-ops."""
    current = logging.getLogRecordFactory()
    if getattr(current, "_nexasales", False):
        return

    def factory(*args, **kwargs):
        record = current(*args, **kwargs)
        record.request_id = request_id_var.get()
        return record

    factory._nexasales = True
    logging.setLogRecordFactory(factory)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
        }
        for field in EXTRA_FIELDS:
            value = getattr(record, field, None)
            if value is not None:
                entry[field] = value
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str, ensure_ascii=False)


def resolve_level() -> int:
    if settings.LOG_LEVEL:
        level = logging.getLevelName(settings.LOG_LEVEL.upper())
        if isinstance(level, int):
            return level
    return logging.DEBUG if settings.DEBUG else logging.INFO


def build_handler() -> logging.Handler:
    handler = logging.StreamHandler(sys.stdout)
    handler.addFilter(RequestIdFilter())
    if settings.LOG_FORMAT == "json":
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(logging.Formatter(TEXT_FORMAT))
    return handler


def setup_logging() -> None:
    _install_record_factory()
    level = resolve_level()
    logging.basicConfig(level=level, handlers=[build_handler()], force=True)

    # Uvicorn installs its own handlers before the app is imported; send its
    # records to the root handler instead so they share the chosen format.
    for name in ("uvicorn", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True
    # Requests are logged by RequestContextMiddleware (with the request id,
    # route and duration), so uvicorn's access log would only duplicate them.
    access = logging.getLogger("uvicorn.access")
    access.handlers.clear()
    access.propagate = False
    access.disabled = True


logger = logging.getLogger("nexasales")
