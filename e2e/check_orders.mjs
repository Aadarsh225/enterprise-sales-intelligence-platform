// Order management E2E through the browser UI (isolated E2E database only).
import { check, launch, summary } from "./cdp.mjs";
import { api, tag } from "./api.mjs";

const T = tag();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const b = await launch();
const dialogText = () => b.eval("document.querySelector('[role=dialog]')?.innerText ?? ''");
const submitDialog = () => b.click("[role=dialog] button[type=submit]");
const closeDialog = async () => { await b.click("[role=dialog] button[aria-label=Close]"); await b.waitFor("!document.querySelector('[role=dialog]')", 5000); };
const waitDialog = (text, ms = 10000) => b.waitFor(`document.querySelector('[role=dialog]')?.innerText.includes(${JSON.stringify(text)})`, ms);
const orderCount = async () => (await api("GET", "/orders")).body.data.length;
const ordersFor = async (customerId) => (await api("GET", "/orders")).body.data.filter((o) => o.customer_id === customerId);

// Fixtures created through the API so the UI test focuses on orders.
const customer = (await api("POST", "/customers", { customer_code: `E2E-OC-${T}`, customer_type: "BUSINESS", company_name: `Order Buyer ${T}` })).body.data;
const p1 = (await api("POST", "/products", { product_code: `E2E-OP1-${T}`, name: `Widget ${T}`, unit_price: "19.99", cost_price: "10.00", quantity_on_hand: 100 })).body.data;
const p2 = (await api("POST", "/products", { product_code: `E2E-OP2-${T}`, name: `Gadget ${T}`, unit_price: "5.25", cost_price: "2.00", quantity_on_hand: 100 })).body.data;
let orderId = null;

try {
  check("fixtures created", Boolean(customer?.id && p1?.id && p2?.id));
  check("admin signs in", await b.login("admin"));
  await b.goto("/orders");
  check("order list loads", await b.waitFor("document.querySelector('table') || document.body.innerText.includes('No orders yet')", 20000));
  const before = await orderCount();

  console.log("== Client-side validation ==");
  await b.waitFor("[...document.querySelectorAll('button')].some(e => e.innerText.trim() === 'New order' && !e.disabled)", 10000);
  await sleep(500); // let customer/product lookups finish
  await b.clickText("New order");
  check("form opens", await b.waitFor("document.querySelector('#order-customer')", 10000));
  await submitDialog();
  await sleep(300);
  let t = await dialogText();
  check("customer, product, price and address required", t.includes("Select a customer.") && t.includes("Select a product.") && t.includes("Required.") && t.includes("Enter at least 5 characters."));
  await b.fill("#item-1-quantity", "0");
  await b.fill("#item-1-price", "1.005");
  await submitDialog();
  await sleep(300);
  t = await dialogText();
  check("zero quantity rejected", t.includes("Whole number of at least 1."));
  check("3-decimal price rejected", t.includes("At most 2 decimal places."));
  await b.fill("#item-1-quantity", "2147483648");
  await b.fill("#item-1-price", "0");
  await submitDialog();
  await sleep(300);
  t = await dialogText();
  check("quantity above INTEGER max rejected", t.includes("Quantity is too large."));
  check("zero price rejected", t.includes("Must be greater than 0."));
  // A value that is not one of the listed options cannot be selected, so a forged UUID never leaves the form.
  await b.fill("#order-customer", "not-a-uuid");
  check("unknown customer value cannot be selected", (await b.eval("document.querySelector('#order-customer').value")) === "");
  check("invalid form sends no request", (await orderCount()) === before);

  console.log("== Product selection and estimate ==");
  await b.fill("#order-customer", customer.id);
  await b.fill("#item-1-price", "");
  await b.fill("#item-1-product", p1.id);
  check("unit price defaults to catalogue price", await b.waitFor("document.querySelector('#item-1-price')?.value === '19.99'", 5000));
  await b.fill("#item-1-quantity", "3");
  await b.clickText("Add item", "document.querySelector('[role=dialog]')");
  await b.waitFor("document.querySelector('#item-2-product')", 5000);
  await b.fill("#item-2-product", p2.id);
  await b.waitFor("document.querySelector('#item-2-price')?.value === '5.25'", 5000);
  await b.fill("#item-2-quantity", "4");
  // 3 x 19.99 + 4 x 5.25 = 59.97 + 21.00 = 80.97
  check("estimated total shown", await b.waitFor("document.querySelector('[data-testid=order-estimate]')?.innerText === '$80.97'", 5000));
  check("estimate labelled as non-authoritative", (await dialogText()).includes("The final total is calculated by the server."));
  await b.fill("#order-shipping", "12 Market Street, Springfield");
  await b.fill("#order-notes", `E2E order ${T}`);

  console.log("== Create (double submit guarded) ==");
  await b.eval(`(() => { const btn = document.querySelector('[role=dialog] button[type=submit]'); btn.click(); btn.click(); document.querySelector('[role=dialog] form').requestSubmit(); return true; })()`);
  check("submit button disabled while pending", (await b.eval("document.querySelector('[role=dialog] button[type=submit]')?.disabled ?? true")) === true);
  check("create shows success with server total", await b.waitFor("document.body.innerText.includes('created. Total $80.97.')", 15000));
  await sleep(1000);
  const mine = await ordersFor(customer.id);
  check("exactly one order stored despite repeated submits", mine.length === 1, `found ${mine.length}`);
  const created = mine[0];
  orderId = created?.id;
  check("stored totals come from backend", created?.total_amount === 80.97 && created.items.length === 2);
  check("billing defaults to shipping address", created?.billing_address === "12 Market Street, Springfield");
  check("row shows order number, customer and total", await b.waitFor(`[...document.querySelectorAll('tbody tr')].some(r => r.innerText.includes(${JSON.stringify(created.order_number)}) && r.innerText.includes('Order Buyer') && r.innerText.includes('$80.97'))`, 10000));

  console.log("== Details and deep link ==");
  await b.click(`button[aria-label='View ${created.order_number}']`);
  check("details load from GET /orders/{id}", await waitDialog(created.id));
  check("URL carries ?view=<id>", (await b.path()) === `/orders?view=${created.id}`);
  t = await dialogText();
  check("details list items and server total", t.includes(`Widget ${T}`) && t.includes(`Gadget ${T}`) && t.includes("$59.97") && t.includes("$21.00") && (await b.eval("document.querySelector('[data-testid=order-total]').innerText")) === "$80.97");
  await closeDialog();
  check("closing removes ?view", (await b.path()) === "/orders");
  await b.goto(`/orders?view=${created.id}`);
  check("deep link opens details", await waitDialog(created.order_number, 20000));
  await closeDialog();
  await b.goto("/orders?view=not-a-uuid");
  await b.waitFor("document.querySelector('table')", 20000);
  await sleep(500);
  check("malformed ?view is ignored (no request, no dialog)", !(await b.eval("Boolean(document.querySelector('[role=dialog]'))")));

  console.log("== Backend validation (missing product) ==");
  const ghost = (await api("POST", "/products", { product_code: `E2E-GH-${T}`, name: `Ghost ${T}`, unit_price: "1.00", cost_price: "0.50", quantity_on_hand: 1 })).body.data;
  await b.clickText("Refresh");
  await b.waitFor(`[...document.querySelectorAll('button')].some(e => e.innerText.trim() === 'New order' && !e.disabled)`, 10000);
  await sleep(1500);
  await b.clickText("New order");
  await b.waitFor("document.querySelector('#order-customer')", 10000);
  await b.fill("#order-customer", customer.id);
  await b.fill("#item-1-product", ghost.id);
  check("ghost product selectable", (await b.eval("document.querySelector('#item-1-product').value")) === ghost.id);
  await b.fill("#order-shipping", "99 Nowhere Road");
  await api("DELETE", `/products/${ghost.id}`); // removed after the form loaded
  await submitDialog();
  check("backend 404 shown in form", await waitDialog("Product not found"));
  check("no order stored for missing product", (await ordersFor(customer.id)).length === 1);
  await closeDialog();

  console.log("== Edit ==");
  await b.click(`button[aria-label='Edit ${created.order_number}']`);
  check("edit form pre-filled", await b.waitFor(`document.querySelector('#item-1-product')?.value === ${JSON.stringify(created.items[0].product_id)} && document.querySelectorAll('[data-testid=order-line]').length === 2`, 5000));
  await b.click("button[aria-label='Remove item 2']");
  await b.waitFor("document.querySelectorAll('[data-testid=order-line]').length === 1", 5000);
  await b.fill("#item-1-quantity", "5");
  await b.fill("#item-1-price", "18.00");
  await submitDialog();
  check("edit shows success with server total", await b.waitFor("document.body.innerText.includes('updated. Total $90.00.')", 15000));
  const updated = (await api("GET", `/orders/${created.id}`)).body.data;
  check("update persisted (items replaced, total recalculated)", updated.items.length === 1 && updated.items[0].quantity === 5 && updated.total_amount === 90);
  check("list shows updated total", await b.waitFor(`[...document.querySelectorAll('tbody tr')].some(r => r.innerText.includes(${JSON.stringify(created.order_number)}) && r.innerText.includes('$90.00'))`, 10000));

  console.log("== Search ==");
  await b.fill("input[aria-label='Search orders']", created.order_number);
  check("search by order number", await b.waitFor("document.querySelectorAll('tbody tr').length === 1", 5000));
  await b.fill("input[aria-label='Search orders']", "zzz-no-match");
  check("no-match empty state", await b.waitFor("document.body.innerText.includes('No matching orders')", 5000));
  await b.fill("input[aria-label='Search orders']", "");

  console.log("== Delete ==");
  await b.click(`button[aria-label='Delete ${created.order_number}']`);
  await b.waitFor("document.querySelector('[role=dialog]')", 5000);
  await b.clickText("Delete order", "document.querySelector('[role=dialog]')");
  check("delete shows success", await b.waitFor(`document.body.innerText.includes('Order ${created.order_number} deleted.')`, 15000));
  check("row removed", await b.waitFor(`![...document.querySelectorAll('tbody tr')].some(r => r.innerText.includes(${JSON.stringify(created.order_number)}))`, 10000));
  check("order deleted in backend (404)", (await api("GET", `/orders/${created.id}`)).status === 404);
  orderId = null;

  check("no browser console errors", b.consoleErrors.length === 0, b.consoleErrors.slice(0, 3).join(" | "));
} finally {
  await b.close();
  if (orderId) await api("DELETE", `/orders/${orderId}`);
  for (const o of await ordersFor(customer.id)) await api("DELETE", `/orders/${o.id}`);
  await api("DELETE", `/products/${p1.id}`);
  await api("DELETE", `/products/${p2.id}`);
  await api("DELETE", `/customers/${customer.id}`);
}
process.exit(summary() ? 0 : 1);
