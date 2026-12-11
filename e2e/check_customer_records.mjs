// Customer list paging and search, addresses, purchase history and address
// prefill on new orders, through the browser UI (isolated E2E database only).
import { check, launch, summary } from "./cdp.mjs";
import { api, apiAs, tag } from "./api.mjs";

const T = tag();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const PREFIX = `E2E-CR-${T}`;
const cleanup = { orders: [], customers: [] };

// Arrange: 27 customers sharing a searchable prefix (more than one 25-row page),
// and one with orders for the purchase history.
for (let n = 1; n <= 27; n++) {
  const r = await api("POST", "/customers", { customer_code: `${PREFIX}-${String(n).padStart(2, "0")}`, customer_type: "BUSINESS", company_name: `Paged Buyer ${T} ${n}` });
  if (r.body?.data?.id) cleanup.customers.push(r.body.data.id);
}
const buyer = (await api("POST", "/customers", { customer_code: `${PREFIX}-BUY`, customer_type: "BUSINESS", company_name: `History Buyer ${T}` })).body.data;
cleanup.customers.push(buyer.id);
const product = (await api("POST", "/products", { product_code: `E2E-CRP-${T}`, name: `History Item ${T}`, unit_price: "40.00", cost_price: "10.00", quantity_on_hand: 30 })).body.data;
for (const quantity of [2, 1]) {
  const r = await api("POST", "/orders", { customer_id: buyer.id, items: [{ product_id: product.id, quantity, unit_price: "40.00" }], shipping_address: "1 Old Road", billing_address: "1 Old Road" });
  if (r.body?.data?.id) cleanup.orders.push(r.body.data.id);
}
await api("POST", "/payments", { order_id: cleanup.orders[0], payment_method: "CASH", amount: "30.00" });

const b = await launch();
const dialog = () => b.eval("document.querySelector('[role=dialog]')?.innerText ?? ''");
const rows = () => b.eval("[...document.querySelectorAll('tbody tr')].map(r => r.innerText)");
try {
  check("fixtures created", cleanup.customers.length === 28 && cleanup.orders.length === 2 && Boolean(product?.id));
  check("admin signs in", await b.login("admin"));

  console.log("== Paging and search ==");
  await b.goto("/customers");
  await b.waitFor("document.querySelector('[data-testid=pager-range]')", 20000);
  await b.fill("input[aria-label='Search customers']", PREFIX);
  check("search runs on the server", await b.waitFor("document.querySelector('[data-testid=pager-range]')?.innerText === 'Showing 1–25 of 28'", 15000));
  check("newest customer first", (await rows())[0]?.includes(`${PREFIX}-BUY`));
  check("Previous disabled on page 1", await b.eval("[...document.querySelectorAll('nav[aria-label=\"Customers pages\"] button')][0].disabled"));
  await b.clickText("Next");
  check("page 2 shows the rest", await b.waitFor("document.querySelector('[data-testid=pager-range]')?.innerText === 'Showing 26–28 of 28'", 15000));
  const page2 = await rows();
  check("page 2 rows are the oldest", page2.length === 3 && page2.some((r) => r.includes(`${PREFIX}-01`)), JSON.stringify(page2.map((r) => r.split("\t")[0])));
  check("Next disabled on the last page", await b.eval("[...document.querySelectorAll('nav[aria-label=\"Customers pages\"] button')][1].disabled"));
  await b.fill("input[aria-label='Search customers']", `${PREFIX}-BUY`);
  check("new search returns to page 1", await b.waitFor("document.querySelector('[data-testid=pager-range]')?.innerText === 'Showing 1–1 of 1'", 15000));
  check("subtitle counts matches", (await b.text()).includes("1 customer found"));

  console.log("== Addresses ==");
  await b.click(`button[aria-label='View ${PREFIX}-BUY']`);
  check("details open with address section", await b.waitFor("document.body.innerText.includes('No addresses recorded.')", 15000));
  await b.clickText("Add address");
  await b.waitFor("document.querySelector('#address-address_line_1')", 5000);
  await b.click("form[aria-label='Add address'] button[type=submit]");
  await sleep(300);
  const errors = await dialog();
  check("required address fields reported", errors.includes("Address line 1 is required.") && errors.includes("City is required.") && errors.includes("Country is required"));
  await b.fill("#address-address_type", "SHIPPING");
  await b.fill("#address-address_line_1", "12 Harbour Road");
  await b.fill("#address-city", "Pune");
  await b.fill("#address-postal_code", "411001");
  await b.fill("#address-country", "India");
  await b.click("#address-is_default");
  await b.click("form[aria-label='Add address'] button[type=submit]");
  check("shipping address added", await b.waitFor("document.querySelectorAll('[data-testid=address-row]').length === 1", 10000));
  check("address shown with default badge", (await dialog()).includes("12 Harbour Road, Pune, 411001, India") && (await dialog()).includes("Default"));

  await b.clickText("Add address");
  await b.waitFor("document.querySelector('#address-address_line_1')", 5000);
  await b.fill("#address-address_type", "BILLING");
  await b.fill("#address-address_line_1", "9 Bank Street");
  await b.fill("#address-city", "Mumbai");
  await b.fill("#address-country", "India");
  await b.click("#address-is_default");
  await b.click("form[aria-label='Add address'] button[type=submit]");
  check("billing address added", await b.waitFor("document.querySelectorAll('[data-testid=address-row]').length === 2", 10000));
  const stored = (await api("GET", `/customers/${buyer.id}/addresses`)).body.data;
  check("addresses stored with defaults", stored.length === 2 && stored.every((a) => a.is_default));

  await b.click("button[aria-label='Edit address 9 Bank Street, Mumbai, India']");
  await b.waitFor("document.querySelector('#address-city')?.value === 'Mumbai'", 5000);
  await b.fill("#address-city", "Navi Mumbai");
  await b.click("form[aria-label='Edit address'] button[type=submit]");
  check("address edited", await b.waitFor("document.querySelector('[role=dialog]').innerText.includes('9 Bank Street, Navi Mumbai, India')", 10000));

  console.log("== Purchase history ==");
  check("history shows order count", await b.waitFor("document.querySelector('[data-testid=history-order-count]')?.innerText === '2'", 10000));
  check("history shows total spent", (await b.eval("document.querySelector('[data-testid=history-total-spent]').innerText")) === "$120.00");
  check("history shows average order", (await b.eval("document.querySelector('[data-testid=history-average]').innerText")) === "$60.00");
  check("history shows balance due", (await b.eval("document.querySelector('[data-testid=history-balance-due]').innerText")) === "$90.00");
  check("history lists both orders", (await b.eval("document.querySelectorAll('[data-testid=history-order]').length")) === 2);
  check("top product listed", (await b.eval("document.querySelector('[data-testid=history-product]')?.innerText ?? ''")).includes(`History Item ${T}`));
  await b.click("[role=dialog] button[aria-label=Close]");
  await b.waitFor("!document.querySelector('[role=dialog]')", 5000);

  console.log("== Order address prefill ==");
  await b.goto("/orders");
  await b.waitFor("[...document.querySelectorAll('button')].some(e => e.innerText.trim() === 'New order' && !e.disabled)", 20000);
  for (let i = 0; i < 10 && !(await b.eval("Boolean(document.querySelector('#order-customer'))")); i++) {
    await b.clickText("New order");
    await sleep(500);
  }
  await b.fill("#order-customer", buyer.id);
  check("shipping filled from default address", await b.waitFor("document.querySelector('#order-shipping')?.value === '12 Harbour Road, Pune, 411001, India'", 10000));
  check("billing filled from default billing address", (await b.eval("document.querySelector('#order-billing').value")) === "9 Bank Street, Navi Mumbai, India");
  check("same-address unticked for different addresses", (await b.eval("document.querySelector('#order-same-address').checked")) === false);
  check("prefill hint shown", (await b.eval("Boolean(document.querySelector('[data-testid=order-address-hint]'))")));
  await b.click("[role=dialog] button[aria-label=Close]");

  console.log("== Removing an address ==");
  await b.goto("/customers");
  await b.waitFor("document.querySelector('input[aria-label=\"Search customers\"]')", 15000);
  await b.fill("input[aria-label='Search customers']", `${PREFIX}-BUY`);
  await b.waitFor(`Boolean(document.querySelector("button[aria-label='View ${PREFIX}-BUY']"))`, 15000);
  await b.click(`button[aria-label='View ${PREFIX}-BUY']`);
  await b.waitFor("document.querySelectorAll('[data-testid=address-row]').length === 2", 15000);
  await b.click("button[aria-label='Remove address 9 Bank Street, Navi Mumbai, India']");
  await b.waitFor("document.querySelector('[role=alertdialog]')", 5000);
  await b.clickText("Remove address", "document.querySelector('[role=alertdialog]')");
  check("address removed", await b.waitFor("document.querySelectorAll('[data-testid=address-row]').length === 1", 10000));
  check("removal stored", (await api("GET", `/customers/${buyer.id}/addresses`)).body.data.length === 1);
  check("admin: no browser console errors", b.consoleErrors.length === 0, b.consoleErrors.slice(0, 3).join(" | "));
} finally {
  await b.close();
}

console.log("== Analyst (read-only) ==");
const rb = await launch();
try {
  check("analyst signs in", await rb.login("analyst"));
  await rb.goto("/customers");
  await rb.waitFor("document.querySelector('input[aria-label=\"Search customers\"]')", 15000);
  await rb.fill("input[aria-label='Search customers']", `${PREFIX}-BUY`);
  await rb.waitFor(`Boolean(document.querySelector("button[aria-label='View ${PREFIX}-BUY']"))`, 15000);
  await rb.click(`button[aria-label='View ${PREFIX}-BUY']`);
  check("analyst sees addresses", await rb.waitFor("document.querySelectorAll('[data-testid=address-row]').length === 1", 15000));
  check("analyst sees purchase history", await rb.waitFor("document.querySelector('[data-testid=history-order-count]')?.innerText === '2'", 15000));
  check("analyst has no address controls", !(await rb.eval("[...document.querySelectorAll('button')].some(e => e.innerText.trim() === 'Add address' || (e.getAttribute('aria-label') ?? '').startsWith('Remove address'))")));
  const forged = await apiAs("analyst", "POST", `/customers/${buyer.id}/addresses`, { address_type: "HOME", address_line_1: "Forged", city: "X", country: "India" });
  check("analyst: backend refuses address create (403)", forged.status === 403);
} finally {
  await rb.close();
}

for (const id of cleanup.orders) await api("DELETE", `/orders/${id}`);
for (const id of cleanup.customers) await api("DELETE", `/customers/${id}`);
await api("DELETE", `/products/${product.id}`);
process.exit(summary() ? 0 : 1);
