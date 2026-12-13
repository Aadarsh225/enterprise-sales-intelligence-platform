// System status (Day 25): request ids, monitoring metrics and the admin-only
// System status page, through the API and the browser UI (isolated E2E
// database only; nothing is written).
import { check, launch, summary } from "./cdp.mjs";
import { API, api, apiAs } from "./api.mjs";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const number = (v) => v.toLocaleString("en-US");

console.log("== API ==");
const generated = await fetch(`${API}/health`);
check("responses carry a generated request id", /^[0-9a-f]{32}$/.test(generated.headers.get("x-request-id") ?? ""));
const traced = await fetch(`${API}/health`, { headers: { "X-Request-ID": "e2e-trace-1" } });
check("a safe incoming request id is echoed", traced.headers.get("x-request-id") === "e2e-trace-1");
const unsafe = await fetch(`${API}/health`, { headers: { "X-Request-ID": "not safe!" } });
check("an unsafe request id is replaced", /^[0-9a-f]{32}$/.test(unsafe.headers.get("x-request-id") ?? ""));

const metrics = await api("GET", "/monitoring/metrics");
const data = metrics.body?.data;
check("admin reads metrics", metrics.status === 200 && metrics.body.success === true);
check("database reported connected", data?.database?.status === "connected", JSON.stringify(data?.database));
check("requests counted", data?.requests?.requests_total > 0);
check(
  "routes are templates, not raw URLs",
  data?.requests?.routes.some((r) => r.route === "/api/v1/health") && data.requests.routes.every((r) => !/[0-9a-f]{8}-[0-9a-f]{4}-/.test(r.route)),
);
check("no secrets in the payload", !/password|secret|token/i.test(JSON.stringify(data?.service ?? {}) + JSON.stringify(data?.database ?? {})));
for (const role of ["manager", "sales", "analyst"]) {
  check(`${role}: API refuses metrics (403)`, (await apiAs(role, "GET", "/monitoring/metrics")).status === 403);
}
check("anonymous: API refuses metrics (401)", (await fetch(`${API}/monitoring/metrics`)).status === 401);

const b = await launch();
try {
  console.log("== Admin UI ==");
  check("admin signs in", await b.login("admin"));
  const links = await b.eval("[...document.querySelectorAll('nav[aria-label=\"Main navigation\"] a')].map(a => a.getAttribute('href'))");
  check("admin sidebar shows System status", links.includes("/system"), JSON.stringify(links));

  await b.goto("/system");
  check("status page loads", await b.waitFor("document.querySelectorAll('[data-testid=system-route]').length > 0", 20000));
  const page = await b.eval("document.body.innerText");
  check("database shown connected", page.includes("Database connected"));
  check("service version shown", page.includes(`${data.service.name} ${data.service.version}`));
  const shown = Number((await b.eval("document.querySelector('[data-testid=system-requests] p:nth-child(2)')?.innerText ?? ''")).replace(/,/g, ""));
  check("request total at least what the API reported", shown >= data.requests.requests_total, `${shown} vs ${data.requests.requests_total}`);
  const firstRoute = await b.eval("document.querySelector('[data-testid=system-route]')?.innerText ?? ''");
  check("busiest endpoint listed first with its count", /^(GET|POST|PUT|PATCH|DELETE)\s/.test(firstRoute) && /\d/.test(firstRoute), firstRoute);

  const before = data.requests.requests_total;
  await b.clickText("Refresh");
  check(
    "refresh reloads the numbers",
    await b.waitFor(`Number((document.querySelector('[data-testid=system-requests] p:nth-child(2)')?.innerText ?? '0').replace(/,/g, '')) > ${before}`, 10000),
  );
  check("admin: no browser console errors", b.consoleErrors.length === 0, b.consoleErrors.slice(0, 3).join(" | "));
} finally {
  await b.close();
}

console.log("== Other roles ==");
for (const role of ["manager", "analyst"]) {
  const rb = await launch();
  try {
    check(`${role} signs in`, await rb.login(role));
    await sleep(300);
    const links = await rb.eval("[...document.querySelectorAll('nav[aria-label=\"Main navigation\"] a')].map(a => a.getAttribute('href'))");
    check(`${role}: sidebar hides System status`, !links.includes("/system") && links.includes("/settings"), JSON.stringify(links));
    await rb.goto("/system");
    check(`${role}: page shows access restricted`, await rb.waitFor("document.body.innerText.includes('Access restricted')", 20000));
    check(`${role}: no metrics rendered`, (await rb.eval("document.querySelectorAll('[data-testid=system-route]').length")) === 0);
  } finally {
    await rb.close();
  }
}

process.exit(summary() ? 0 : 1);
