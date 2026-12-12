// Forecast, churn risk and anomaly insights, through the browser UI
// (isolated E2E database only). Every figure is compared with the API.
import { execFileSync } from "node:child_process";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { check, launch, summary } from "./cdp.mjs";
import { api, apiAs } from "./api.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const python = join(HERE, "..", "backend", "venv", "Scripts", "python.exe");
const seeded = execFileSync(python, [join(HERE, "seed_history.py")], { encoding: "utf8" }).trim();

const money = (v) => new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(v);
const number = (v) => v.toLocaleString("en-US");
const rows = (b, testId) => b.eval(`[...document.querySelectorAll('[data-testid=${testId}] tbody tr')].map(r => r.innerText)`);
const text = (b, testId) => b.eval(`document.querySelector('[data-testid=${testId}]')?.innerText ?? ''`);
const today = new Date();
const daysAgo = (n) => new Date(Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate() - n)).toISOString().slice(0, 10);

const b = await launch();
try {
  check("history seeded", /seeded|already seeded/.test(seeded), seeded);
  check("sales signs in", await b.login("sales"));
  const links = await b.eval("[...document.querySelectorAll('nav[aria-label=\"Main navigation\"] a')].map(a => a.getAttribute('href'))");
  check("sidebar links insights", links.includes("/insights"), JSON.stringify(links));

  console.log("== Forecast ==");
  const weekly = (await api("GET", "/insights/forecast")).body.data;
  check("weekly forecast available from the seeded history", weekly.available && weekly.forecast.length === 8, weekly.reason ?? "");
  await b.goto("/insights");
  check("forecast chart drawn", await b.waitFor("document.querySelector('[data-testid=forecast-chart] svg path')", 20000));
  check("legend names recorded, forecast and range", (await text(b, "forecast-legend")).replace(/\s+/g, " ") === "Recorded Forecast 80% range");
  const method = await text(b, "forecast-method");
  check("method and history length stated", method.startsWith(`${weekly.method}, fitted on ${number(weekly.history.length)} weeks.`), method);
  check(
    "backtest stated with the API's errors",
    weekly.backtest ? method.includes(`average error ${money(weekly.backtest.mae)}, against ${money(weekly.backtest.naive_mae)}`) : !method.includes("Backtest"),
    method,
  );
  await b.hydrated("select[aria-label='Forecast period']");
  await b.clickText("Show table");
  await b.waitFor("document.querySelector('[data-testid=forecast-table]')", 5000);
  const weekRows = await rows(b, "forecast-table");
  check("one row per forecast week", weekRows.length === weekly.forecast.length);
  const f0 = weekly.forecast[0];
  check("first week matches the API", weekRows[0]?.startsWith("Week of") && [f0.value, f0.lower, f0.upper].every((v) => weekRows[0].includes(money(v))), weekRows[0]);

  await b.fill("select[aria-label='Forecast period']", "day");
  const daily = (await api("GET", "/insights/forecast?granularity=day")).body.data;
  check("daily forecast loads", await b.waitFor(`document.querySelectorAll('[data-testid=forecast-table] tbody tr').length === ${daily.forecast.length} && document.querySelector('[data-testid=forecast-panel]')?.getAttribute('aria-busy') === 'false'`, 15000));
  check("daily first row matches the API", (await rows(b, "forecast-table"))[0]?.includes(money(daily.forecast[0].value)));

  await b.fill("select[aria-label='Forecast measure']", "orders");
  const orders = (await api("GET", "/insights/forecast?granularity=day&metric=orders")).body.data;
  check("order-count forecast loads", await b.waitFor(`document.querySelector('[data-testid=forecast-panel]')?.getAttribute('aria-busy') === 'false' && !document.querySelector('[data-testid=forecast-table] tbody tr')?.innerText.includes('$')`, 15000));
  check("order-count values match the API", (await rows(b, "forecast-table"))[0]?.includes(number(orders.forecast[0].value)));

  await b.fill("select[aria-label='Forecast period']", "month");
  const monthly = (await api("GET", "/insights/forecast?granularity=month&metric=orders")).body.data;
  if (monthly.available) {
    check("monthly forecast loads", await b.waitFor(`document.querySelectorAll('[data-testid=forecast-table] tbody tr').length === ${monthly.forecast.length}`, 15000));
  } else {
    check("monthly shortfall explained as the API says", await b.waitFor(`document.querySelector('[data-testid=forecast-unavailable]')?.innerText.includes(${JSON.stringify(monthly.reason)})`, 15000), monthly.reason);
  }

  console.log("== Churn risk ==");
  const churn = (await api("GET", "/insights/churn/summary")).body.data;
  check("churn scores available", churn.available, churn.reason ?? "");
  await b.waitFor("document.querySelector('[data-testid=churn-levels]')", 15000);
  for (const level of churn.levels) {
    const card = await text(b, `churn-level-${level.risk_level}`);
    check(`${level.risk_level} risk card matches the API`, card.includes(number(level.customers)) && card.includes(money(level.monetary)), card);
  }
  check("typical gap stated", (await text(b, "churn-panel")).includes(`typical gap across customers: ${number(churn.typical_gap_days)} days`));
  const first = (await api("GET", "/insights/churn?limit=25")).body.data;
  check("pager shows the total", (await b.eval("document.querySelector('[data-testid=churn-panel] [data-testid=pager-range]')?.innerText")) === `Showing 1–${Math.min(25, first.total)} of ${first.total}`);
  const firstRow = (await rows(b, "churn-table"))[0] ?? "";
  check("highest risk first, as the API orders it", firstRow.includes(first.items[0].customer_code) && firstRow.includes(`${Math.round(first.items[0].churn_risk * 100)}%`), firstRow);
  await b.fill("select[aria-label='Risk level']", "high");
  const high = (await api("GET", "/insights/churn?risk_level=high")).body.data;
  check("high-risk filter applied", await b.waitFor(`document.querySelector('[data-testid=churn-panel] [data-testid=pager-range]')?.innerText.endsWith('of ${high.length}')`, 10000));
  const highRows = await rows(b, "churn-table");
  check("every row is high risk", highRows.every((r) => r.includes("High")), JSON.stringify(highRows.slice(0, 2)));
  check("the lapsed history customer is high risk", high.some((c) => c.customer_code === "E2E-HIST-6") && highRows.some((r) => r.includes("E2E-HIST-6")));

  console.log("== Unusual activity ==");
  await b.hydrated("select[aria-label='Anomaly period']");
  await b.fill("select[aria-label='Anomaly period']", "30");
  const days30 = (await api("GET", `/insights/anomalies/days?date_from=${daysAgo(29)}&date_to=${daysAgo(0)}`)).body.data;
  const orders30 = (await api("GET", `/insights/anomalies/orders?date_from=${daysAgo(29)}&date_to=${daysAgo(0)}`)).body.data;
  const spikeDay = daysAgo(10);
  check("API flags the seeded spike day", days30.days.some((d) => d.day === spikeDay && d.direction === "high"));
  check("API flags the seeded large order", orders30.orders.some((o) => o.order_number === `E2E-HIST-${spikeDay}` && o.direction === "high"));
  check("unusual days table matches the API", await b.waitFor(`document.querySelectorAll('[data-testid=unusual-days-table] tbody tr').length === ${days30.days.length}`, 15000));
  const dayRows = await rows(b, "unusual-days-table");
  const spike = days30.days.find((d) => d.day === spikeDay);
  check("spike day row shows value and typical", dayRows.some((r) => r.includes("Higher") && r.includes(money(spike.order_value)) && r.includes(money(spike.expected_value))), JSON.stringify(dayRows));
  check("unusual orders table matches the API", await b.waitFor(`document.querySelectorAll('[data-testid=unusual-orders-table] tbody tr').length === ${orders30.orders.length}`, 15000));
  const big = orders30.orders.find((o) => o.order_number === `E2E-HIST-${spikeDay}`);
  check("typical order value stated", (await text(b, "unusual-orders")).includes(`(typical ${money(orders30.typical_order_value)})`));
  await b.eval(`[...document.querySelectorAll('[data-testid=unusual-orders-table] a')].find(a => a.innerText === ${JSON.stringify(big.order_number)})?.click()`);
  check("order link opens the order", await b.waitFor(`location.pathname === '/orders' && location.search.includes(${JSON.stringify(big.order_id)})`, 15000));

  console.log("== Access ==");
  check("analyst can read insights", (await apiAs("analyst", "GET", "/insights/forecast")).status === 200);
  check("no-role user refused", (await apiAs("norole", "GET", "/insights/churn")).status === 403);
  check("no console errors", b.consoleErrors.length === 0, JSON.stringify(b.consoleErrors.slice(0, 3)));
} finally {
  await b.close();
}
process.exit(summary() ? 0 : 1);
