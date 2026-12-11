// Customer management E2E through the browser UI.
import { check, launch, summary } from "./cdp.mjs";
import { api, tag } from "./api.mjs";

const T = tag();
const CODE = `E2E-C-${T}`;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const b = await launch();
const dialogText = () => b.eval("document.querySelector('[role=dialog]')?.innerText ?? ''");
const submitDialog = () => b.click("[role=dialog] button[type=submit]");
const rowExists = (code) => b.eval(`[...document.querySelectorAll('tbody tr')].some(r => r.innerText.includes(${JSON.stringify(code)}))`);

try {
  check("admin signs in", await b.login("admin"));
  await b.goto("/customers");
  check("customer list loads", await b.waitFor("document.querySelector('table') || document.body.innerText.includes('No customers yet')", 20000));
  check("sidebar marks Customers active", await b.eval("document.querySelector('aside a[aria-current=page]')?.innerText.trim() === 'Customers'"));
  const before = (await api("GET", "/customers")).body.data.length;

  console.log("== Client-side validation ==");
  await b.clickText("New customer");
  await b.waitFor("document.querySelector('#customer-customer_code')");
  await submitDialog();
  await b.waitFor("document.querySelector('[role=dialog]').innerText.includes('Customer code is required')", 5000);
  check("empty code is rejected", (await dialogText()).includes("Customer code is required."));
  await b.fill("#customer-customer_code", "AB");
  await b.fill("#customer-email", "not-an-email");
  await submitDialog();
  await sleep(300);
  const t1 = await dialogText();
  check("short code is rejected", t1.includes("Use 3 to 30 characters."));
  check("invalid email is rejected", t1.includes("Enter a valid email address."));
  check("invalid form sends no request", (await api("GET", "/customers")).body.data.length === before);

  console.log("== Create ==");
  await b.fill("#customer-customer_code", CODE);
  await b.fill("#customer-company_name", "E2E Customer Ltd");
  await b.fill("#customer-email", "buyer@e2e.example.com");
  await b.fill("#customer-phone", "+1 555 0100");
  await submitDialog();
  check("create shows success", await b.waitFor(`document.body.innerText.includes('Customer ${CODE} created.')`, 15000));
  check("dialog closes after create", await b.waitFor("!document.querySelector('[role=dialog]')", 5000));
  check("new customer appears in list", await b.waitFor(`[...document.querySelectorAll('tbody tr')].some(r => r.innerText.includes(${JSON.stringify(CODE)}))`, 10000));
  const created = (await api("GET", "/customers")).body.data.find((c) => c.customer_code === CODE);
  check("customer stored in backend with a UUID", /^[0-9a-f-]{36}$/.test(created?.id ?? ""), created?.id);

  console.log("== Duplicate code ==");
  await b.clickText("New customer");
  await b.waitFor("document.querySelector('#customer-customer_code')");
  await b.fill("#customer-customer_code", CODE);
  await submitDialog();
  check("duplicate code shows backend 409 message", await b.waitFor("document.querySelector('[role=dialog]')?.innerText.includes('Customer code already exists')", 10000));
  check("duplicate not stored", (await api("GET", "/customers")).body.data.filter((c) => c.customer_code === CODE).length === 1);
  await b.click("[role=dialog] button[aria-label=Close]");
  await b.waitFor("!document.querySelector('[role=dialog]')", 5000);

  console.log("== Details ==");
  await b.click(`button[aria-label='View ${CODE}']`);
  check("details load from GET /customers/{id}", await b.waitFor(`document.querySelector('[role=dialog]')?.innerText.includes(${JSON.stringify(created.id)})`, 10000));
  const details = await dialogText();
  check("details show stored fields", details.includes("E2E Customer Ltd") && details.includes("buyer@e2e.example.com") && details.includes("Business"));
  await b.click("[role=dialog] button[aria-label=Close]");
  await b.waitFor("!document.querySelector('[role=dialog]')", 5000);

  console.log("== Edit ==");
  await b.click(`button[aria-label='Edit ${CODE}']`);
  await b.waitFor("document.querySelector('#customer-company_name')?.value === 'E2E Customer Ltd'", 5000);
  check("edit form is pre-filled", await b.eval("document.querySelector('#customer-customer_code').value") === CODE);
  await b.fill("#customer-company_name", "E2E Customer Renamed");
  await submitDialog();
  check("edit shows success", await b.waitFor(`document.body.innerText.includes('Customer ${CODE} updated.')`, 15000));
  check("list shows updated name", await b.waitFor("document.body.innerText.includes('E2E Customer Renamed')", 10000));
  check("update persisted in backend", (await api("GET", `/customers/${created.id}`)).body.data.company_name === "E2E Customer Renamed");

  console.log("== Search ==");
  // Search runs on the server after a short pause in typing.
  await b.fill("input[aria-label='Search customers']", "renamed");
  check("search finds the customer", await b.waitFor(`[...document.querySelectorAll('tbody tr')].length > 0 && [...document.querySelectorAll('tbody tr')].every(r => r.innerText.toLowerCase().includes('renamed')) && [...document.querySelectorAll('tbody tr')].some(r => r.innerText.includes(${JSON.stringify(CODE)}))`, 10000));
  await b.fill("input[aria-label='Search customers']", "zzz-no-match");
  check("search empty state", await b.waitFor("document.body.innerText.includes('No matching customers')", 10000));
  await b.fill("input[aria-label='Search customers']", CODE);
  await b.waitFor(`Boolean(document.querySelector("button[aria-label='Delete ${CODE}']"))`, 10000);

  console.log("== Delete blocked by an order ==");
  const product = (await api("POST", "/products", { product_code: `E2E-CP-${T}`, name: "Customer Test Product", unit_price: "5.00", cost_price: "2.00", quantity_on_hand: 5, is_active: true })).body.data;
  const order = (await api("POST", "/orders", { customer_id: created.id, items: [{ product_id: product.id, quantity: 1, unit_price: "5.00" }], shipping_address: "1 Test Lane", billing_address: "1 Test Lane" })).body.data;
  await b.click(`button[aria-label='Delete ${CODE}']`);
  await b.waitFor("document.querySelector('[role=dialog]')", 5000);
  await b.clickText("Delete customer", "document.querySelector('[role=dialog]')");
  check("409 explained in the dialog", await b.waitFor("document.querySelector('[role=dialog]')?.innerText.includes('Customer has existing orders and cannot be deleted')", 10000));
  check("customer still exists", (await api("GET", `/customers/${created.id}`)).status === 200);
  await b.clickText("Cancel", "document.querySelector('[role=dialog]')");
  await api("DELETE", `/orders/${order.id}`);
  await api("DELETE", `/products/${product.id}`);

  console.log("== Delete ==");
  await b.click(`button[aria-label='Delete ${CODE}']`);
  await b.waitFor("document.querySelector('[role=dialog]')", 5000);
  await b.clickText("Delete customer", "document.querySelector('[role=dialog]')");
  check("delete shows success", await b.waitFor(`document.body.innerText.includes('Customer ${CODE} deleted.')`, 15000));
  check("row removed after refresh", await b.waitFor(`![...document.querySelectorAll('tbody tr')].some(r => r.innerText.includes(${JSON.stringify(CODE)}))`, 10000));
  check("customer deleted in backend (404)", (await api("GET", `/customers/${created.id}`)).status === 404);

  check("no browser console errors", b.consoleErrors.length === 0, b.consoleErrors.slice(0, 3).join(" | "));
} finally {
  await b.close();
}
process.exit(summary() ? 0 : 1);
