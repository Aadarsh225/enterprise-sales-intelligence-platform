"""Authentication checks through the Next.js frontend (test backend on :8001)."""
import sys

from lib import USERS, check, fake_jwt, login, request, session_cookie, summary

print("== Route protection without a session ==")
for path in ("/", "/customers", "/products", "/orders"):
    r = request("GET", path)
    loc = (r.header("location") or [""])[0]
    check(f"GET {path} redirects to login", r.status in (307, 308) and loc.startswith("/login?next="), f"{r.status} -> {loc}")
r = request("GET", "/login")
check("GET /login renders", r.status == 200 and "Sign in" in r.text, str(r.status))

print("== Login failures ==")
r = request("POST", "/api/auth/login", {"email": USERS["admin"]["email"], "password": "Wrong-Password-123"})
check("wrong password -> 401", r.status == 401 and r.json().get("detail") == "Invalid email or password", str(r.status))
check("wrong password sets no session cookie", session_cookie(r) is None)
r = request("POST", "/api/auth/login", {"email": "nobody@nexasales-test.example.com", "password": "Whatever-123"})
check("unknown email -> same 401", r.status == 401 and r.json().get("detail") == "Invalid email or password", str(r.status))
r = request("POST", "/api/auth/login", {"email": "not-an-email", "password": "short"})
check("invalid input -> 422", r.status == 422, str(r.status))
r = request("POST", "/api/auth/login", {"email": 1})
check("missing fields -> 422", r.status == 422, str(r.status))
r = request("POST", "/api/auth/login", {"email": USERS["admin"]["email"], "password": USERS["admin"]["password"]},
            origin="https://evil.example")
check("cross-site login attempt -> 403", r.status == 403 and session_cookie(r) is None, str(r.status))

print("== Successful login ==")
r, token = login("admin")
raw = session_cookie(r) or ""
check("valid login -> 200", r.status == 200, str(r.status))
check("session cookie is HttpOnly", "httponly" in raw.lower())
check("session cookie is SameSite=Strict", "samesite=strict" in raw.lower())
check("session cookie has a lifetime", "max-age=" in raw.lower())
check("token is not in the response body", "access_token" not in r.text and (token or "x") not in r.text)
check("password is not in the response body", USERS["admin"]["password"] not in r.text and "password" not in r.text.lower())
check("response includes the user", r.json()["data"]["user"]["email"] == USERS["admin"]["email"])

print("== Authenticated session ==")
r = request("GET", "/api/backend/auth/me", cookie=token)
me = r.json()["data"] if r.status == 200 else {}
check("/auth/me through gateway -> 200", r.status == 200, str(r.status))
check("/auth/me returns the signed-in user", me.get("email") == USERS["admin"]["email"])
r = request("GET", "/", cookie=token)
check("dashboard page loads with session", r.status == 200, str(r.status))
r = request("GET", "/login", cookie=token)
check("signed-in user is sent from /login to /", r.status in (307, 308) and (r.header("location") or [""])[0] == "/",
      str(r.status))

print("== Expired and invalid tokens ==")
expired = fake_jwt(-60)
r = request("GET", "/customers", cookie=expired)
loc = (r.header("location") or [""])[0]
check("expired cookie -> redirect to login with reason=expired", r.status in (307, 308) and "reason=expired" in loc, loc)
check("expired cookie is deleted", any("nexasales_session=;" in c for c in r.header("set-cookie")))
forged = fake_jwt(+600)
r = request("GET", "/api/backend/auth/me", cookie=forged)
check("forged (unsigned) token rejected by backend -> 401", r.status == 401, str(r.status))
check("forged token cookie is cleared", any("nexasales_session=;" in c for c in r.header("set-cookie")))
r = request("GET", "/api/backend/customers", cookie="garbage")
check("garbage cookie -> 401", r.status == 401, str(r.status))

print("== Logout ==")
r = request("POST", "/api/auth/logout", cookie=token)
check("logout -> 204", r.status == 204, str(r.status))
check("logout deletes the cookie", any("nexasales_session=;" in c for c in r.header("set-cookie")))
r = request("GET", "/orders")
check("after logout (no cookie) protected page redirects", r.status in (307, 308), str(r.status))
r = request("POST", "/api/auth/logout", cookie=token, origin="https://evil.example")
check("cross-site logout -> 403", r.status == 403, str(r.status))

sys.exit(0 if summary() else 1)
