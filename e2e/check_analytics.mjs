// Sales analytics and customer segments, through the browser UI
// (isolated E2E database only). Every figure is compared with the API.
import { check, launch, summary } from "./cdp.mjs";
import { api, apiAs, tag } from "./api.mjs";

const T = tag();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const money = (v) => new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(v);
const today = new Date().toISOString().slice(0, 10);
const kpi = (b, key) => b.eval(`document.querySelector('[data-testid=kpi-${key}] [data-testid=kpi-value]')?.innerText ?? ''`);
const rows = (b, testId) => b.eval(`[...document.querySelectorAll('[data-testid=${testId}] tbody tr')].map(r => r.innerText)`);

// Fixtures: one customer with two orders today, so it is certain to be scored.
const before = (await api("GET", "/analytics/summary")).body.data;
const customer = (await api("POST", "/customers", { customer_code: `E2E-AN-${T}`, customer_type: "BUSINESS", company_name: `Analytics Buyer ${T}`, email: `an.${T.toLowerCase()}@example.com` })).body.data;
const product = (await api("POST", "/products", { product_code: `E2E-AN-${T}`, name: `Analytics Item ${T}`, unit_price: "40.00", cost_price: "10.00", quantity_on_hand: 50 })).body.data;
const order = (quantity) =>
  api("POST", "/orders", {
    customer_id: customer.id,
    items: [{ product_id: product.id, quantity, unit_price: "40.00" }],
    shipping_address: "1 Market Street",
    billing_address: "1 Market Street",
  });
const placed = [await order(2), await order(1)].map((r) => r.body.data);
const after = (await api("GET", "/analytics/summary")).body.data;

const b = await launch();
try {
  check("fixtures created", Boolean(customer?.id && product?.id && placed.every((o) => o?.id)));
  check("API counts the new orders", after.current.orders - before.current.orders === 2, `${before.current.orders} -> ${after.current.orders}`);
  check("API adds their value", Math.abs(after.current.order_value - before.current.order_value - 120) < 0.005);

  check("analyst signs in", await b.login("analyst"));
  const links = await b.eval("[...document.querySelectorAll('nav[aria-label=\"Main navigation\"] a')].map(a => a.getAttribute('href'))");
  check("sidebar links analytics and segments", links.includes("/analytics") && links.includes("/analytics/segments"), JSON.stringify(links));

  console.log("== KPIs (last 30 days) ==");
  await b.goto("/analytics");
  await b.waitFor("document.querySelector('[data-testid=kpi-cards]')", 20000);
  await b.hydrated("[data-testid=period-picker] button");
  const summary30 = (await api("GET", "/analytics/summary")).body.data;
  check("orders KPI", (await kpi(b, "orders")) === summary30.current.orders.toLocaleString("en-US"));
  check("order value KPI", (await kpi(b, "order_value")) === money(summary30.current.order_value));
  check("average order KPI", (await kpi(b, "average_order_value")) === money(summary30.current.average_order_value));
  check("payments KPI", (await kpi(b, "payments_received")) === money(summary30.current.payments_received));
  check("customers KPI", (await kpi(b, "customers")) === summary30.current.customers.toLocaleString("en-US"));
  const change = summary30.change_percent.orders;
  const changeText = await b.eval("document.querySelector('[data-testid=kpi-orders] p:last-child')?.innerText ?? ''");
  check(
    "orders change matches the API",
    change === null ? changeText.startsWith("No data in the previous 30 days") : changeText.includes(`${Math.abs(change).toFixed(1)}%`) || changeText.startsWith("No change"),
    changeText,
  );
  check("30 days preset selected", await b.eval("document.querySelector('[data-testid=period-picker] button[aria-pressed=true]')?.innerText === '30 days'"));
  check("subtitle names the period", /Sales from recorded orders, .+ \(UTC\)/.test(await b.text()));

  console.log("== Trend ==");
  check("trend chart drawn", await b.waitFor("document.querySelector('[data-testid=trend-chart] svg path')", 15000));
  const daily = (await api("GET", "/analytics/trend")).body.data;
  await b.clickText("Show table");
  await b.waitFor("document.querySelector('[data-testid=trend-table]')", 5000);
  const dayRows = await rows(b, "trend-table");
  check("one table row per day", dayRows.length === daily.points.length && daily.points.length === 30, `${dayRows.length}`);
  const last = daily.points.at(-1);
  check("today's row matches the API", last.period_start === today && dayRows.at(-1).includes(money(last.order_value)) && dayRows.at(-1).split("\t")[1]?.trim() === last.orders.toLocaleString("en-US"), dayRows.at(-1));
  await b.fill("select[aria-label='Group by']", "week");
  const weekly = (await api("GET", "/analytics/trend?granularity=week")).body.data;
  check("weekly grouping reloads", await b.waitFor(`document.querySelectorAll('[data-testid=trend-table] tbody tr').length === ${weekly.points.length} && document.querySelector('[data-testid=trend-panel]')?.getAttribute('aria-busy') === 'false'`, 10000));
  check("weekly rows say 'Week of'", (await rows(b, "trend-table")).every((r) => r.startsWith("Week of")));
  const weekTotal = weekly.points.reduce((s, p) => s + p.order_value, 0);
  check("weekly total equals the KPI", Math.abs(weekTotal - summary30.current.order_value) < 0.005, `${weekTotal}`);
  await b.clickText("Show chart");
  check("chart view restored", await b.waitFor("document.querySelector('[data-testid=trend-chart]')", 5000));

  console.log("== Breakdowns ==");
  const status = (await api("GET", "/analytics/status")).body.data;
  await b.waitFor("document.querySelector('[data-testid=status-table]')", 10000);
  const statusRows = await rows(b, "status-table");
  check("six status rows", statusRows.length === 6);
  const pending = status.statuses.find((s) => s.status === "PENDING");
  const pendingRow = statusRows.find((r) => r.toUpperCase().startsWith("PENDING")) ?? "";
  check("pending row matches the API", pendingRow.includes(money(pending.order_value)) && pendingRow.split("\t")[1]?.trim() === pending.orders.toLocaleString("en-US"), pendingRow);
  const topCustomers = (await api("GET", "/analytics/top-customers?limit=5")).body.data.customers;
  const customerRows = await rows(b, "customers-table");
  check("top customers match the API", customerRows.length === topCustomers.length && topCustomers.every((c, i) => customerRows[i].includes(c.customer_code) && customerRows[i].includes(money(c.order_value))));
  const topProducts = (await api("GET", "/analytics/top-products?limit=5")).body.data.products;
  const productRows = await rows(b, "products-table");
  check("top products match the API", productRows.length === topProducts.length && topProducts.every((p, i) => productRows[i].includes(p.product_code)));
  const categories = (await api("GET", "/analytics/categories")).body.data.categories;
  check("categories match the API", (await rows(b, "categories-table")).length === categories.length);
  check("unassigned orders listed", (await rows(b, "salespeople-table")).some((r) => r.startsWith("Unassigned")));

  console.log("== Periods ==");
  await b.clickText("7 days");
  const summary7 = (await api("GET", `/analytics/summary?date_to=${today}&date_from=${new Date(Date.now() - 6 * 86400000).toISOString().slice(0, 10)}`)).body.data;
  check("7-day period loads", await b.waitFor(`document.querySelector('[data-testid=kpi-orders] p:last-child')?.innerText.includes('7 days')`, 10000));
  check("7-day orders KPI", (await kpi(b, "orders")) === summary7.current.orders.toLocaleString("en-US"));
  await b.clickText("12 months");
  check("12 months groups by week", await b.waitFor("document.querySelector(\"select[aria-label='Group by']\")?.value === 'week'", 10000));
  await b.clickText("Custom");
  check("custom range form opens", await b.waitFor("document.querySelector('[data-testid=period-picker] input[type=date]')", 5000));
  await b.eval(`(() => { const [a] = document.querySelectorAll('[data-testid=period-picker] input[type=date]'); const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set; set.call(a, '2099-01-01'); a.dispatchEvent(new Event('input', { bubbles: true })); })()`);
  check("reversed range rejected", await b.waitFor("document.querySelector('[data-testid=period-picker] [role=alert]') && [...document.querySelectorAll('[data-testid=period-picker] button')].find(e => e.innerText === 'Apply')?.disabled", 5000));
  await b.eval(`(() => { const [a, z] = document.querySelectorAll('[data-testid=period-picker] input[type=date]'); const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set; set.call(a, '${today}'); a.dispatchEvent(new Event('input', { bubbles: true })); set.call(z, '${today}'); z.dispatchEvent(new Event('input', { bubbles: true })); })()`);
  await sleep(200);
  await b.clickText("Apply");
  const todaySummary = (await api("GET", `/analytics/summary?date_from=${today}&date_to=${today}`)).body.data;
  check("custom single day applied", await b.waitFor(`document.querySelector('[data-testid=kpi-orders] [data-testid=kpi-value]')?.innerText === ${JSON.stringify(todaySummary.current.orders.toLocaleString("en-US"))} && document.querySelector('[data-testid=kpi-orders] p:last-child')?.innerText.includes('1 day')`, 10000));
  check("custom preset marked", await b.eval("document.querySelector('[data-testid=period-picker] button[aria-pressed=true]')?.innerText === 'Custom'"));

  console.log("== Customer segments ==");
  const segments = (await api("GET", "/analytics/rfm/segments")).body.data;
  const ours = (await api("GET", "/analytics/rfm")).body.data.find((c) => c.customer_id === customer.id);
  check("our customer is scored", ours?.frequency === 2 && ours.monetary === 120 && ours.recency_days === 0, JSON.stringify(ours));
  await b.goto("/analytics/segments");
  await b.waitFor("document.querySelector('[data-testid=segments-table]')", 20000);
  check("header title is the segments page", (await b.eval("document.querySelector('header h2')?.innerText")) === "Customer segments");
  check("only the segments nav item is active", (await b.eval("[...document.querySelectorAll('nav[aria-label=\"Main navigation\"] a.bg-blue-600')].map(a => a.getAttribute('href'))")).join() === "/analytics/segments");
  check("scored customer count shown", (await b.text()).includes(`${segments.customers.toLocaleString("en-US")} scored customer`));
  const segmentRows = await rows(b, "segments-table");
  check("ten segments listed", segmentRows.length === 10);
  for (const s of segments.segments.filter((s) => s.customers > 0)) {
    const row = segmentRows.find((r) => r.startsWith(s.segment)) ?? "";
    check(`${s.segment} row matches the API`, row.includes(money(s.monetary)) && row.includes(`${s.share_percent.toFixed(1)}%`), row);
  }
  await b.waitFor("document.querySelector('[data-testid=rfm-table]')", 10000);
  const pageSize = Math.min(25, segments.customers);
  check("first page of customers", (await rows(b, "rfm-table")).length === pageSize);
  check("pager shows the total", (await b.eval("document.querySelector('[data-testid=pager-range]')?.innerText")) === `Showing 1–${pageSize} of ${segments.customers}`);
  await b.hydrated("select[aria-label='Segment']");
  await b.fill("select[aria-label='Segment']", ours.segment);
  const inSegment = segments.segments.find((s) => s.segment === ours.segment).customers;
  check("segment filter applied", await b.waitFor(`document.querySelector('[data-testid=pager-range]')?.innerText === 'Showing 1–${Math.min(25, inSegment)} of ${inSegment}'`, 10000));
  const filtered = await rows(b, "rfm-table");
  check("every row is in the segment", filtered.every((r) => r.split("\t")[1] === ours.segment), JSON.stringify(filtered.slice(0, 3)));
  if (inSegment <= 25) {
    const row = filtered.find((r) => r.includes(`E2E-AN-${T}`)) ?? "";
    check("our customer listed with score", row.includes(ours.rfm_score) && row.includes(money(120)) && row.includes("0 days ago"), row);
  }
  await b.fill("select[aria-label='Segment']", "");
  await b.fill("input[type=date]", "2000-01-01");
  check("scoring as of 2000 finds nobody", await b.waitFor("document.body.innerText.includes('No customers to score')", 10000));

  console.log("== Roles ==");
  for (const role of ["sales", "manager"]) {
    const { status: code } = await apiAs(role, "GET", "/analytics/rfm/segments");
    check(`${role} can read segments`, code === 200);
  }
  check("no-role user refused", (await apiAs("norole", "GET", "/analytics/summary")).status === 403);
  check("no console errors", b.consoleErrors.length === 0, JSON.stringify(b.consoleErrors.slice(0, 3)));
} finally {
  await b.close();
}
process.exit(summary() ? 0 : 1);
