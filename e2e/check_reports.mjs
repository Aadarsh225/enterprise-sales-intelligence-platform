// Reports (Day 31): sales by region, cohorts, inventory turnover and the
// ranked sales reports, with CSV download (isolated E2E database only).
// Creates one customer with an address, two products and one order, then
// deletes them.
import { BASE, check, launch, summary } from "./cdp.mjs";
import { api, apiAs, tag } from "./api.mjs";

const T = tag();
const COUNTRY = `E2E-Land-${T}`;
const CODE = `E2E-RPT-${T}`;
const RISKY = `E2E-RPX-${T}`;

const customer = (await api("POST", "/customers", { customer_code: `E2E-RC-${T}`, customer_type: "BUSINESS", company_name: `Reports Buyer ${T}` })).body.data;
const address = await api("POST", `/customers/${customer.id}/addresses`, {
  address_type: "SHIPPING", address_line_1: "1 Report Road", city: "Reportville", state_province: "Reportshire", country: COUNTRY, is_default: true,
});
check("customer with an address created", address.status === 201);
const product = (await api("POST", "/products", { product_code: CODE, name: `Report Widget ${T}`, unit_price: "10.00", cost_price: "4.00", quantity_on_hand: 50 })).body.data;
// A name a spreadsheet would run as a formula. The high price keeps the
// product and its buyer within the top-100 ranked reports.
const risky = (await api("POST", "/products", { product_code: RISKY, name: `=1+2 ${T}`, unit_price: "99999.00", cost_price: "1.00", quantity_on_hand: 5 })).body.data;
const order = (await api("POST", "/orders", {
  customer_id: customer.id,
  items: [{ product_id: product.id, quantity: 3, unit_price: "10.00" }, { product_id: risky.id, quantity: 1, unit_price: "99999.00" }],
  shipping_address: "1 Report Road", billing_address: "1 Report Road",
})).body.data;
check("order created", Boolean(order?.id));

const b = await launch();
const rows = () => b.eval("[...document.querySelectorAll('[data-testid=report-row]')].map(r => [...r.children].map(c => c.innerText.trim()))");
const headers = () => b.eval("[...document.querySelectorAll('[data-testid=report-table] th')].map(h => h.innerText.trim())");
const choose = async (label, value) => {
  await b.fill(`select[aria-label='${label}']`, value);
  return b.waitFor("document.querySelector('[data-testid=report]')?.dataset.state === 'ready'", 20000);
};
// Capture the CSV the page offers instead of saving a file.
const captureCsv = async () => {
  await b.eval(`window.__csv = null;
    URL.createObjectURL = (blob) => { window.__csv = blob; return 'blob:captured'; };
    URL.revokeObjectURL = () => {};
    window.__click ??= HTMLAnchorElement.prototype.click;
    HTMLAnchorElement.prototype.click = function () { if (!this.href.startsWith('blob:')) window.__click.call(this); };
    true`);
  await b.clickText("Download CSV");
  await b.waitFor("window.__csv !== null", 5000);
  return b.eval("window.__csv.text()");
};

try {
  console.log("== Page ==");
  check("analyst signs in", await b.login("analyst"));
  check("Reports is in the navigation", await b.waitFor("!!document.querySelector('a[href=\"/reports\"]')", 15000));
  await b.goto("/reports");
  check("region report loads by default", await b.waitFor("document.querySelector('[data-testid=report-title]')?.innerText === 'Sales by region' && document.querySelector('[data-testid=report]')?.dataset.state === 'ready'", 20000));

  console.log("== Sales by region ==");
  let region = (await rows()).find((r) => r[0] === COUNTRY);
  check("customer's country listed", Boolean(region), JSON.stringify(region));
  check("orders, customers and value for the country", region && region[1] === "1" && region[2] === "1" && region[3] === "$100,029.00", JSON.stringify(region));
  await choose("Group by", "city");
  check("city level adds state and city columns", (await headers()).slice(0, 3).join("|").toLowerCase() === "country|state / province|city");
  region = (await rows()).find((r) => r[0] === COUNTRY);
  check("state and city shown", region && region[1] === "Reportshire" && region[2] === "Reportville", JSON.stringify(region));
  const regionCsv = await captureCsv();
  check("CSV has a header row", regionCsv.startsWith("Country,State / province,City,Orders,Customers,Order value,Share\r\n"), regionCsv.slice(0, 80));
  check("CSV row carries raw numbers", regionCsv.includes(`${COUNTRY},Reportshire,Reportville,1,1,100029,`), regionCsv.slice(0, 300));

  console.log("== Customer cohorts ==");
  await choose("Report", "cohorts");
  check("cohort report shown", await b.waitFor("document.querySelector('[data-testid=report-title]')?.innerText === 'Customer cohorts'", 10000));
  const month = new Date().toISOString().slice(0, 7);
  const cohort = (await rows()).find((r) => r[0] === month);
  check("this month's cohort includes new customers", cohort && Number(cohort[1].replace(/,/g, "")) >= 1, JSON.stringify(cohort));
  check("month 0 is 100%", cohort && cohort[2] === "100.0%", JSON.stringify(cohort));
  check("average row shown", (await rows()).some((r) => r[0] === "Average"));
  check("retention cells are shaded", await b.eval("[...document.querySelectorAll('[data-testid=report-row] td')].some(td => td.className.includes('bg-blue-700'))"));
  await choose("Number of cohorts", "6");
  check("six cohorts after changing the range", (await rows()).filter((r) => r[0] !== "Average").length === 6);

  console.log("== Inventory turnover ==");
  await choose("Report", "turnover");
  check("turnover report shown", await b.waitFor("document.querySelector('[data-testid=report-title]')?.innerText === 'Inventory turnover'", 10000));
  await b.waitFor(`[...document.querySelectorAll('[data-testid=report-row]')].some(r => r.innerText.includes(${JSON.stringify(CODE)}))`, 20000);
  const turn = (await rows()).find((r) => r[0] === CODE);
  // Created today with 50 units, 3 sold: opening 0, closing 47, average 23.5.
  check("ledger figures for the product", turn && turn[2] === "0" && turn[3] === "47" && turn[4] === "23.50" && turn[5] === "3", JSON.stringify(turn));
  check("turnover, days of stock and cost of units sold", turn && turn[6] === "0.13" && turn[7] === "705" && turn[8] === "$12.00", JSON.stringify(turn));
  check("summary note explains the figures", (await b.eval("document.querySelector('[data-testid=report-note]')?.innerText ?? ''")).includes("Turnover is units sold"));

  console.log("== Ranked reports ==");
  check("products report ready", await choose("Report", "products"));
  const productCsv = await captureCsv();
  check("formula-like names are neutralised in CSV", productCsv.includes(`'=1+2 ${T}`) && !productCsv.includes(`,=1+2 ${T}`), productCsv.slice(0, 200));
  for (const [id, title] of [["customers", "Sales by customer"], ["categories", "Sales by category"], ["salespeople", "Sales by salesperson"]]) {
    await choose("Report", id);
    check(`${title} renders`, (await b.eval("document.querySelector('[data-testid=report-title]')?.innerText")) === title);
    if (id === "customers") check("customer report lists the buyer", (await rows()).some((r) => r[0] === `E2E-RC-${T}`));
  }

  console.log("== Print ==");
  await b.eval("window.__printed = false; window.print = () => { window.__printed = true; }; true");
  await b.clickText("Print");
  check("print opens the browser's print dialog", await b.waitFor("window.__printed === true", 5000));
  check("controls are hidden when printing", await b.eval("document.querySelector('select[aria-label=Report]').closest('.print\\\\:hidden') !== null"));
  check("no browser console errors", b.consoleErrors.length === 0, b.consoleErrors.slice(0, 3).join(" | "));
} finally {
  await b.close();
}

console.log("== API ==");
check("invalid cohort month refused (422)", (await apiAs("sales", "GET", "/analytics/cohorts?month_to=2026-13")).status === 422);
check("invalid region level refused (422)", (await apiAs("sales", "GET", "/analytics/regions?level=planet")).status === 422);
check("users without a role refused (403)", (await apiAs("norole", "GET", "/analytics/inventory-turnover")).status === 403);

await api("DELETE", `/orders/${order.id}`);
await api("DELETE", `/products/${product.id}`);
await api("DELETE", `/products/${risky.id}`);
await api("DELETE", `/customers/${customer.id}`);
check("frontend still served", (await fetch(`${BASE}/login`)).status === 200);

process.exit(summary() ? 0 : 1);
