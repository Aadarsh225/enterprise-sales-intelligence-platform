// Refresh-token sessions (Day 30), through the browser and the API (isolated
// E2E database only). Access-token expiry is simulated by removing or
// replacing the access cookie, so the run does not wait for real expiry.
import { BASE, check, launch, summary, USERS } from "./cdp.mjs";
import { API, api } from "./api.mjs";

const SESSION = "nexasales_session";
const REFRESH = "nexasales_refresh";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function apiLogin(role) {
  const r = await fetch(`${API}/auth/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(USERS[role]) });
  return (await r.json()).data;
}
const refresh = (token) =>
  fetch(`${API}/auth/refresh`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: token }) });

// A token that looks valid for an hour but has no valid signature.
function forgedToken() {
  const enc = (o) => Buffer.from(JSON.stringify(o)).toString("base64url");
  return `${enc({ alg: "HS256", typ: "JWT" })}.${enc({ sub: "00000000-0000-0000-0000-000000000000", exp: Math.floor(Date.now() / 1000) + 3600 })}.forged`;
}

console.log("== API ==");
const session = await apiLogin("sales");
check("login returns a refresh token", typeof session.refresh_token === "string" && session.refresh_token.length >= 43);
const first = await refresh(session.refresh_token);
const rotated = (await first.json()).data;
check("refresh returns new tokens", first.status === 200 && rotated.refresh_token !== session.refresh_token);
const me = await fetch(`${API}/auth/me`, { headers: { Authorization: `Bearer ${rotated.access_token}` } });
check("refreshed access token works", me.status === 200);
const race = await refresh(session.refresh_token);
check("parallel refresh within the grace period gets no new refresh token", race.status === 200 && (await race.json()).data.refresh_token === null);
check("unknown refresh token refused (401)", (await refresh("not-a-token")).status === 401);
check("access token is not a refresh token (401)", (await refresh(session.access_token)).status === 401);

const b = await launch();
try {
  console.log("== Cookies ==");
  check("sales signs in", await b.login("sales"));
  const access = await b.cookie(SESSION);
  const refreshCookie = await b.cookie(REFRESH);
  check("refresh cookie set", refreshCookie !== null);
  check("refresh cookie is HttpOnly and SameSite=Strict", refreshCookie?.httpOnly === true && refreshCookie?.sameSite === "Strict");
  check("refresh cookie outlives the access cookie", refreshCookie && access && refreshCookie.expires > access.expires + 3600);
  check("page scripts cannot read the refresh cookie", !(await b.eval(`document.cookie.includes('${REFRESH}')`)));

  console.log("== Expired access token, page load ==");
  // Tokens issued within the same second are identical; wait so the new one differs.
  await sleep(1100);
  await b.deleteCookie(SESSION);
  await b.goto("/customers");
  check("page opens without signing in again", await b.waitFor("location.pathname === '/customers' && document.body.innerText.includes('Customers')", 20000));
  const renewed = await b.cookie(SESSION);
  const rotatedCookie = await b.cookie(REFRESH);
  check("new access cookie stored", renewed !== null && renewed.value !== access?.value);
  check("refresh cookie rotated", rotatedCookie !== null && rotatedCookie.value !== refreshCookie?.value);
  const spent = await refresh(refreshCookie.value);
  check("old refresh token is spent (no new token)", spent.status === 200 && (await spent.json()).data.refresh_token === null);

  console.log("== Expired access token, API call ==");
  await b.deleteCookie(SESSION);
  const status = await b.eval("fetch('/api/backend/customers?limit=1').then(r => r.status)");
  check("API call succeeds through the gateway", status === 200);
  check("gateway stored a new access cookie", (await b.cookie(SESSION)) !== null);

  console.log("== Rejected access token is retried ==");
  await b.setCookie(SESSION, forgedToken());
  const retried = await b.eval("fetch('/api/backend/auth/me').then(r => r.status)");
  check("401 retried after a refresh", retried === 200);
  check("forged access cookie replaced", (await b.cookie(SESSION))?.value.endsWith(".forged") === false);

  console.log("== Session over ==");
  // Leave the app first: a request from the open page could otherwise refresh
  // the session with the still-valid refresh cookie and overwrite the cookies set below.
  await b.send("Page.navigate", { url: "about:blank" });
  await sleep(500);
  await b.deleteCookie(SESSION);
  await b.setCookie(REFRESH, "revoked-or-unknown");
  await b.goto("/orders");
  check("redirected to sign in", await b.waitFor("location.pathname === '/login' && location.search.includes('reason=expired')", 20000));
  const left = [await b.cookie(SESSION), await b.cookie(REFRESH)].filter(Boolean).map((c) => `${c.name}=${c.value.slice(0, 12)}`);
  check("both cookies removed", left.length === 0, left.join(" "));

  console.log("== Sign-out ends the session ==");
  check("signs in", await b.login("sales"));
  const before = (await b.cookie(REFRESH)).value;
  check("signs out", await b.logout());
  check("both cookies removed on sign-out", (await b.cookie(SESSION)) === null && (await b.cookie(REFRESH)) === null);
  check("signed-out refresh token refused (401)", (await refresh(before)).status === 401);
  check("no browser console errors", b.consoleErrors.filter((e) => !/401/.test(e)).length === 0, b.consoleErrors.slice(0, 3).join(" | "));
} finally {
  await b.close();
}

console.log("== Reuse after the grace period ==");
const victim = await apiLogin("analyst");
const next = (await (await refresh(victim.refresh_token)).json()).data.refresh_token;
await sleep(32_000);
check("replaced token presented again is refused (401)", (await refresh(victim.refresh_token)).status === 401);
check("the whole session is revoked", (await refresh(next)).status === 401);
const events = (await api("GET", "/audit-logs?action=REFRESH_TOKEN_REUSED&limit=5")).body.data.items;
check("reuse recorded in the audit log", events.some((e) => e.user_email === USERS.analyst.email));
check("frontend still served", (await fetch(`${BASE}/login`)).status === 200);

process.exit(summary() ? 0 : 1);
