// Security hardening (Day 27): response headers on pages, the API gateway and
// the API, and sign-in throttling shown in the login form. Uses a random
// unregistered email, so no E2E account is ever locked.
import { BASE, check, launch, summary } from "./cdp.mjs";
import { API, tag } from "./api.mjs";

const T = tag().toLowerCase();
const LIMIT = 5;

console.log("== Page headers ==");
for (const path of ["/login", "/"]) {
  const r = await fetch(`${BASE}${path}`, { redirect: "manual" });
  const h = r.headers;
  check(`${path}: nosniff`, h.get("x-content-type-options") === "nosniff");
  check(`${path}: framing denied`, h.get("x-frame-options") === "DENY" && (h.get("content-security-policy") ?? "").includes("frame-ancestors 'none'"));
  check(`${path}: referrer policy`, h.get("referrer-policy") === "strict-origin-when-cross-origin");
  check(`${path}: HSTS`, (h.get("strict-transport-security") ?? "").startsWith("max-age="));
  check(`${path}: no X-Powered-By`, !h.has("x-powered-by"));
}

console.log("== API headers ==");
const api = await fetch(`${API}/health`);
check("API: nosniff and framing denied", api.headers.get("x-content-type-options") === "nosniff" && api.headers.get("x-frame-options") === "DENY");
check("API: data is not cached", api.headers.get("cache-control") === "no-store");
const gateway = await fetch(`${BASE}/api/backend/health`);
check("gateway: page headers present", gateway.headers.get("x-frame-options") === "DENY");

console.log("== Sign-in throttling ==");
const email = `throttle-${T}@example.com`;
const attempt = () =>
  fetch(`${API}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password: `Wrong-${T}-Passw0rd!` }),
  });
const statuses = [];
for (let i = 0; i < LIMIT; i++) statuses.push((await attempt()).status);
check(`first ${LIMIT} failures answered 401`, statuses.every((s) => s === 401), JSON.stringify(statuses));
const locked = await attempt();
check("next attempt refused with 429", locked.status === 429);
check("Retry-After header set", Number(locked.headers.get("retry-after")) > 0);

const b = await launch();
try {
  await b.goto("/login");
  await b.hydrated("button[type=submit]");
  await b.fill("#email", email);
  await b.fill("#password", `Wrong-${T}-Passw0rd!`);
  await b.click("button[type=submit]");
  check(
    "login form explains the lock",
    await b.waitFor("document.body.innerText.includes('Too many failed sign-in attempts. Try again in')", 15000),
  );
  check("still on the login page", await b.eval("location.pathname === '/login'"));
  check("no session cookie", !(await b.jsCanSeeCookie()));
} finally {
  await b.close();
}

process.exit(summary() ? 0 : 1);
