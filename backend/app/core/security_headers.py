"""Security headers on every API response (Day 27).

The API serves JSON (plus the interactive docs at /docs and /redoc), so:

* ``X-Content-Type-Options: nosniff`` - browsers must not guess content types;
* ``X-Frame-Options: DENY`` and ``frame-ancestors 'none'`` - never framed;
* ``Referrer-Policy: no-referrer`` - no URLs leak to other sites;
* ``Cache-Control: no-store`` on API data - responses hold business and
  personal data and must not be kept by browsers or shared caches.

A header the endpoint already set is left alone.
"""
from app.core.config import settings

_COMMON = (
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"content-security-policy", b"frame-ancestors 'none'"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
)
_NO_STORE = (b"cache-control", b"no-store")


class SecurityHeadersMiddleware:
    def __init__(self, app):
        self.app = app
        self.api_prefix = settings.API_V1_PREFIX

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        extra = list(_COMMON)
        if scope.get("path", "").startswith(self.api_prefix):
            extra.append(_NO_STORE)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {name.lower() for name, _ in headers}
                headers.extend((name, value) for name, value in extra if name not in present)
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)
