// UX/quality E2E: navigation has no broken links, Analytics and Settings show real data,
// unknown routes get a 404 page, and pages fit a phone-width viewport. Isolated E2E DB only.
import { check, launch, summary, BASE } from "./cdp.mjs";
import { api } from "./api.mjs";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const money = (v) => new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(v);
const b = await launch();

try {
  check("admin signs in", await b.login("admin"));

  console.log("== Every navigation link resolves ==");
  const links = await b.eval("[...new Set([...document.querySelectorAll('a[href^=\"/\"]')].map(a => a.getAttribute('href')))]");
  check("sidebar exposes the expected links", ["/", "/customers", "/products", "/categories", "/suppliers", "/inventory", "/orders", "/payments", "/employees", "/departments", "/targets", "/analytics", "/analytics/segments", "/insights", "/settings"].every((h) => links.includes(h)), JSON.stringify(links));
  for (const href of links) {
    const r = await fetch(`${BASE}${href}`, { redirect: "manual" });
    // Without a session the proxy redirects to /login; a broken link would be a 404.
    check(`GET ${href} is not a 404 (status ${r.status})`, r.status !== 404 && r.status < 500);
    await b.goto(href);
    check(`${href} renders without the 404 page`, await b.waitFor("document.querySelector('main') && !document.body.innerText.includes('Page not found')", 20000));
  }
  check("dead header search/notification controls removed", !(await b.eval("!!document.querySelector('[aria-label=Notifications]') || !!document.querySelector('header input')")));

  console.log("== Analytics uses real data ==");
  const sales = (await api("GET", "/analytics/summary")).body.data;
  await b.goto("/analytics");
  await b.waitFor("document.querySelector('[data-testid=kpi-cards]')", 20000);
  const t = await b.text();
  check("analytics explains its definitions", t.includes("Order value is the total of non-cancelled orders placed in the period"));
  check("no invented conversion figures", !/conversion rate/i.test(t));
  const kpiOrders = await b.eval("document.querySelector('[data-testid=kpi-orders] [data-testid=kpi-value]')?.innerText");
  check("orders KPI matches the analytics API", kpiOrders === sales.current.orders.toLocaleString("en-US"), `${kpiOrders} vs ${sales.current.orders}`);
  check("order value KPI matches the analytics API", (await b.eval("document.querySelector('[data-testid=kpi-order_value] [data-testid=kpi-value]')?.innerText")) === money(sales.current.order_value));

  console.log("== Settings shows the account from /auth/me ==");
  await b.goto("/settings");
  await b.waitFor("document.querySelector('[data-testid=permissions-table]')", 20000);
  const s = await b.text();
  check("settings shows email and role", s.includes("e2e-admin@nexasales-test.example.com") && s.includes("ADMIN"));
  const cells = await b.eval("[...document.querySelectorAll('[data-testid=permissions-table] tbody td span')].map(s => s.classList.contains('text-green-700'))");
  // 5 resources (customers, products, orders, employees, sales targets) x 4 actions.
  check("admin has every permission cell allowed", cells.length === 20 && cells.every(Boolean), `${cells.filter(Boolean).length}/${cells.length}`);
  check("header title follows the page", (await b.eval("document.querySelector('header h2')?.innerText")) === "Settings");

  console.log("== 404 page ==");
  await b.goto("/no-such-page");
  check("unknown route shows the not-found page", await b.waitFor("document.body.innerText.includes('Page not found')", 20000));
  check("not-found page links back to dashboard", await b.eval("!!document.querySelector('a[href=\"/\"]')"));

  console.log("== Phone-width layout (375px) ==");
  await b.send("Emulation.setDeviceMetricsOverride", { width: 375, height: 800, deviceScaleFactor: 2, mobile: true });
  for (const path of ["/", "/customers", "/products", "/categories", "/suppliers", "/inventory", "/orders", "/payments", "/employees", "/departments", "/targets", "/analytics", "/analytics/segments", "/insights", "/settings"]) {
    await b.goto(path);
    await b.waitFor("document.querySelector('main') && !document.body.innerText.includes('Loading')", 20000);
    await sleep(300);
    const overflow = await b.eval("document.documentElement.scrollWidth - window.innerWidth");
    check(`${path} has no page-level horizontal overflow at 375px`, overflow <= 0, `overflow ${overflow}px`);
  }
  await b.goto("/orders");
  await b.waitFor("document.querySelector('button[aria-label=\"Toggle navigation menu\"]')", 20000);
  await b.hydrated("button[aria-label='Toggle navigation menu']");
  await b.click("button[aria-label='Toggle navigation menu']");
  check("mobile menu opens", await b.waitFor("!!document.querySelector('nav[aria-label=\"Mobile navigation\"]')", 5000));
  await b.eval("[...document.querySelectorAll('nav[aria-label=\"Mobile navigation\"] a')].find(a => a.getAttribute('href') === '/analytics').click()");
  check("mobile menu navigates", await b.waitFor("location.pathname === '/analytics'", 10000));
  await b.goto("/orders");
  await b.waitFor("document.querySelector('tbody tr') || document.body.innerText.includes('No orders yet')", 20000);
  await b.waitFor("[...document.querySelectorAll('button')].some(e => e.innerText.trim() === 'New order' && !e.disabled)", 10000);
  await sleep(800);
  await b.clickText("New order");
  await b.waitFor("document.querySelector('#order-customer')", 10000);
  const dialogFits = await b.eval("(() => { const d = document.querySelector('[role=dialog]').getBoundingClientRect(); return d.left >= 0 && d.right <= window.innerWidth + 1; })()");
  check("order dialog fits the phone viewport", dialogFits);

  check("no browser console errors", b.consoleErrors.length === 0, b.consoleErrors.slice(0, 3).join(" | "));
} finally {
  await b.close();
}
process.exit(summary() ? 0 : 1);
