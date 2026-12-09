"""Minimal HTTP helpers for end-to-end checks through the Next.js frontend.

Never prints tokens or passwords.
"""
import base64
import http.client
import json
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOST, PORT = "127.0.0.1", 3001
ORIGIN = f"http://{HOST}:{PORT}"
USERS = json.loads((HERE / "users.json").read_text(encoding="utf-8"))

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, info: str = "") -> bool:
    results.append((name, bool(ok), info))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" ({info})" if info else ""))
    return bool(ok)


class Resp:
    def __init__(self, status, headers, body):
        self.status = status
        self.headers = headers
        self.text = body.decode("utf-8", errors="replace")

    def json(self):
        return json.loads(self.text) if self.text else None

    def header(self, name):
        return [v for k, v in self.headers if k.lower() == name.lower()]


def request(method, path, body=None, cookie=None, origin=ORIGIN, headers=None, timeout=120):
    conn = http.client.HTTPConnection(HOST, PORT, timeout=timeout)
    h = {"Accept": "*/*"}
    if body is not None:
        h["Content-Type"] = "application/json"
    if origin and method != "GET":
        h["Origin"] = origin
    if cookie:
        h["Cookie"] = f"nexasales_session={cookie}"
    h.update(headers or {})
    conn.request(method, path, body=json.dumps(body) if body is not None else None, headers=h)
    r = conn.getresponse()
    resp = Resp(r.status, r.getheaders(), r.read())
    conn.close()
    return resp


def session_cookie(resp):
    for value in resp.header("set-cookie"):
        if value.startswith("nexasales_session="):
            return value
    return None


def login(role):
    user = USERS[role]
    r = request("POST", "/api/auth/login", {"email": user["email"], "password": user["password"]})
    raw = session_cookie(r)
    token = raw.split(";", 1)[0].split("=", 1)[1] if raw else None
    return r, token


def fake_jwt(exp_offset_seconds):
    """A structurally valid but unsigned token: only for testing expiry handling."""
    def b64(obj):
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=").decode()
    return f"{b64({'alg': 'HS256', 'typ': 'JWT'})}.{b64({'sub': 'x', 'exp': int(time.time()) + exp_offset_seconds})}.c2ln"


def summary():
    passed = sum(ok for _, ok, _ in results)
    print(f"\nSUMMARY: {passed}/{len(results)} checks passed")
    return passed == len(results)
