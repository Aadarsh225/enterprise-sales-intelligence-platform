// Inventory E2E through the browser UI (isolated E2E database only).
import { check, launch, summary } from "./cdp.mjs";
import { api, apiAs, tag } from "./api.mjs";

const T = tag();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const dialogText = () => b.eval("document.querySelector('[role=dialog]')?.innerText ?? ''");
const submitDialog = () => b.click("[role=dialog] button[type=submit]");
const level = async (id) => (await api("GET", `/inventory/${id}`)).body.data;
const ledger = async (id) => (await api("GET", `/inventory/movements?product_id=${id}`)).body.data;
const rowOf = (code) => `[...document.querySelectorAll('tbody tr')].find(r => r.innerText.includes(${JSON.stringify(code)}))`;
const openMovement = async (code) => {
  await b.click(`button[aria-label='Record movement ${code}']`);
  return b.waitFor("document.querySelector('#movement-quantity')", 5000);
};

// Fixtures through the API. Opening stock is recorded in the ledger.
const customer = (await api("POST", "/customers", { customer_code: `E2E-IC-${T}`, customer_type: "BUSINESS", company_name: `Stock Buyer ${T}` })).body.data;
const A = (await api("POST", "/products", { product_code: `E2E-IA-${T}`, name: `Stocked ${T}`, unit_price: "3.00", cost_price: "1.00", quantity_on_hand: 10 })).body.data;
const B = (await api("POST", "/products", { product_code: `E2E-IB-${T}`, name: `Scarce ${T}`, unit_price: "3.00", cost_price: "1.00", quantity_on_hand: 2 })).body.data;
await api("PUT", `/inventory/${B.id}/reorder-level`, { reorder_level: 5 });
let orderId = null;

const b = await launch();
try {
  check("fixtures created", Boolean(customer?.id && A?.id && B?.id));
  check("opening stock recorded in the ledger", (await ledger(A.id)).length === 1);
  check("admin signs in", await b.login("admin"));

  console.log("== Stock levels ==");
  await b.goto("/inventory");
  check("inventory page lists products", await b.waitFor(`${rowOf(A.product_code)} && ${rowOf(B.product_code)}`, 20000));
  check("well-stocked product shows In stock", (await b.eval(`${rowOf(A.product_code)}.innerText`)).includes("In stock"));
  const rowB = await b.eval(`${rowOf(B.product_code)}.innerText`);
  check("product at or below its reorder level shows Low stock", rowB.includes("Low stock") && rowB.includes("5"));
  const lowCount = (await api("GET", "/inventory?low_stock=true")).body.data.length;
  check("subtitle counts low-stock products from the API", (await b.text()).includes(`${lowCount} low on stock`));
  await b.click("#low-stock-only");
  check("low-stock filter hides stocked products", await b.waitFor(`!${rowOf(A.product_code)} && ${rowOf(B.product_code)}`, 5000));
  await b.click("#low-stock-only");
  await b.fill("input[aria-label='Search inventory']", A.product_code);
  check("search by product code", await b.waitFor("document.querySelectorAll('tbody tr').length === 1", 5000));
  await b.fill("input[aria-label='Search inventory']", "");

  console.log("== Movement validation ==");
  check("movement form opens", await openMovement(A.product_code));
  check("form shows available stock", (await b.eval("document.querySelector('[data-testid=movement-available]').innerText")) === "10");
  await submitDialog();
  await sleep(300);
  check("quantity required", (await dialogText()).includes("Quantity is required."));
  await b.fill("#movement-quantity", "-3");
  await submitDialog();
  await sleep(300);
  check("negative purchase rejected", (await dialogText()).includes("Whole number of at least 1."));
  await b.fill("#movement-type", "DAMAGE");
  await b.fill("#movement-quantity", "11");
  await submitDialog();
  await sleep(300);
  check("stock out above available rejected", (await dialogText()).includes("Only 10 available."));
  await b.fill("#movement-type", "ADJUSTMENT");
  await b.fill("#movement-quantity", "0");
  await submitDialog();
  await sleep(300);
  check("zero adjustment rejected", (await dialogText()).includes("Cannot be zero."));
  check("invalid form sends no request", (await ledger(A.id)).length === 1);

  console.log("== Stock in (double submit guarded) ==");
  await b.fill("#movement-type", "PURCHASE");
  await b.fill("#movement-quantity", "5");
  await b.fill("#movement-notes", `Delivery ${T}`);
  await b.eval(`(() => { const btn = document.querySelector('[role=dialog] button[type=submit]'); btn.click(); btn.click(); document.querySelector('[role=dialog] form').requestSubmit(); return true; })()`);
  check("purchase shows success", await b.waitFor(`document.body.innerText.includes('Purchase of +5 recorded for ${A.product_code}. On hand: 15.')`, 15000));
  await sleep(800);
  check("exactly one movement stored despite repeated submits", (await ledger(A.id)).length === 2);
  check("stock increased in the API", (await level(A.id)).quantity_on_hand === 15);
  check("row shows the new quantity", await b.waitFor(`${rowOf(A.product_code)}?.innerText.includes('15')`, 10000));

  console.log("== Stock out refused by the server ==");
  await openMovement(A.product_code);
  await b.fill("#movement-type", "DAMAGE");
  await b.fill("#movement-quantity", "10");
  // Someone else removes stock after the form opened.
  check("API stock out succeeds", (await api("POST", "/inventory/movements", { product_id: A.id, transaction_type: "DAMAGE", quantity: 10 })).status === 201);
  await submitDialog();
  check("server's insufficient-stock message shown on the field", await b.waitFor(`document.querySelector('#movement-quantity-msg')?.innerText === 'Insufficient stock for ${A.product_code}: 5 available, 10 requested'`, 10000));
  check("refused movement not stored", (await level(A.id)).quantity_on_hand === 5);
  await b.fill("#movement-type", "ADJUSTMENT");
  await b.fill("#movement-quantity", "-2");
  await b.fill("#movement-notes", "Stock count");
  await submitDialog();
  check("negative adjustment recorded", await b.waitFor(`document.body.innerText.includes('Adjustment of −2 recorded for ${A.product_code}. On hand: 3.')`, 15000));

  console.log("== Reorder level ==");
  await b.click(`button[aria-label='Reorder level ${B.product_code}']`);
  await b.waitFor("document.querySelector('#reorder-level')", 5000);
  check("reorder form pre-filled", (await b.eval("document.querySelector('#reorder-level').value")) === "5");
  await b.fill("#reorder-level", "-1");
  await submitDialog();
  await sleep(300);
  check("negative reorder level rejected", (await dialogText()).includes("Whole number of 0 or more."));
  await b.fill("#reorder-level", "1");
  await submitDialog();
  check("reorder level saved", await b.waitFor(`document.body.innerText.includes('Reorder level for ${B.product_code} set to 1.')`, 10000));
  check("product no longer low on stock", await b.waitFor(`${rowOf(B.product_code)}?.innerText.includes('In stock')`, 10000));
  check("API agrees", (await level(B.id)).low_stock === false && (await level(B.id)).reorder_level === 1);

  console.log("== Orders take stock ==");
  await b.goto("/orders");
  await b.waitFor("[...document.querySelectorAll('button')].some(e => e.innerText.trim() === 'New order' && !e.disabled)", 20000);
  // Retry the click: it can land before the page has attached its handlers.
  let formOpen = false;
  for (let i = 0; i < 10 && !formOpen; i++) {
    await b.clickText("New order");
    formOpen = await b.waitFor("document.querySelector('#order-customer')", 1500);
  }
  check("order form opens", formOpen);
  await sleep(300);
  check("product picker shows stock", await b.waitFor(`[...document.querySelectorAll('#item-1-product option')].some(o => o.value === ${JSON.stringify(A.id)} && o.textContent.includes('3 in stock'))`, 5000));
  await b.fill("#order-customer", customer.id);
  await b.fill("#item-1-product", A.id);
  await b.fill("#item-1-quantity", "4");
  await b.fill("#order-shipping", "7 Stock Street, Springfield");
  await submitDialog();
  check("order beyond stock refused in the form", await b.waitFor(`document.querySelector('[role=dialog]')?.innerText.includes('Insufficient stock for ${A.product_code}: 3 available, 4 requested')`, 10000));
  await b.fill("#item-1-quantity", "2");
  await submitDialog();
  check("order within stock created", await b.waitFor("document.body.innerText.includes('created. Total $6.00.')", 15000));
  const order = (await api("GET", "/orders")).body.data.find((o) => o.customer_id === customer.id);
  orderId = order?.id;
  check("order took the stock", (await level(A.id)).quantity_on_hand === 1);

  console.log("== Stock history ==");
  await b.goto("/inventory");
  await b.waitFor(rowOf(A.product_code), 20000);
  await b.click(`button[aria-label='History ${A.product_code}']`);
  check("history lists every movement", await b.waitFor("document.querySelectorAll('[data-testid=movement-row]').length === 5", 10000));
  const rows = await b.eval("[...document.querySelectorAll('[data-testid=movement-row]')].map(r => r.innerText)");
  check("newest first: the order's sale", rows[0].includes("Sale") && rows[0].includes("−2") && rows[0].includes(order.order_number));
  check("adjustment, damage, purchase and opening stock follow",
    rows[1].includes("Adjustment") && rows[1].includes("−2") && rows[1].includes("Stock count")
    && rows[2].includes("Damage") && rows[2].includes("−10")
    && rows[3].includes("Purchase") && rows[3].includes("+5") && rows[3].includes(`Delivery ${T}`)
    && rows[4].includes("Opening stock") && rows[4].includes("+10"));
  const recordedBy = (await ledger(A.id)).find((e) => e.transaction_type === "PURCHASE")?.created_by_name;
  check("movements show who recorded them", Boolean(recordedBy) && rows[3].includes(recordedBy), recordedBy);
  await b.clickText(`Order ${order.order_number}`, "document.querySelector('[role=dialog]')");
  check("sale links to its order", await b.waitFor(`location.pathname === '/orders' && document.querySelector('[role=dialog]')?.innerText.includes(${JSON.stringify(order.order_number)})`, 20000));

  console.log("== Deleting an order returns its stock ==");
  await b.goto("/orders");
  await b.waitFor(`document.querySelector("button[aria-label='Delete ${order.order_number}']")`, 20000);
  await b.click(`button[aria-label='Delete ${order.order_number}']`);
  await b.waitFor("document.querySelector('[role=dialog]')", 5000);
  await b.clickText("Delete order", "document.querySelector('[role=dialog]')");
  check("order deleted", await b.waitFor(`document.body.innerText.includes('Order ${order.order_number} deleted.')`, 15000));
  orderId = null;
  check("stock returned", (await level(A.id)).quantity_on_hand === 3);
  check("return recorded in the ledger", (await ledger(A.id))[0].transaction_type === "RETURN");

  check("no browser console errors", b.consoleErrors.length === 0, b.consoleErrors.slice(0, 3).join(" | "));
} finally {
  await b.close();
}

console.log("== Role-based inventory controls ==");
for (const [role, canManage] of [["manager", true], ["sales", false], ["analyst", false]]) {
  const rb = await launch();
  try {
    check(`${role} signs in`, await rb.login(role));
    await rb.goto("/inventory");
    await rb.waitFor(`document.querySelector("button[aria-label='History ${A.product_code}']")`, 20000);
    const has = (label) => rb.eval(`Boolean(document.querySelector("button[aria-label='${label} ${A.product_code}']"))`);
    check(`${role}: history available`, await has("History"));
    check(`${role}: stock controls ${canManage ? "shown" : "hidden"}`, (await has("Record movement")) === canManage && (await has("Reorder level")) === canManage);
    check(`${role}: no browser console errors`, rb.consoleErrors.length === 0, rb.consoleErrors.slice(0, 3).join(" | "));
  } finally {
    await rb.close();
  }
  const r = await apiAs(role, "POST", "/inventory/movements", { product_id: A.id, transaction_type: "PURCHASE", quantity: 1 });
  check(`${role}: backend ${canManage ? "accepts" : "refuses (403)"} a stock movement`, r.status === (canManage ? 201 : 403));
}

if (orderId) await api("DELETE", `/orders/${orderId}`);
await api("DELETE", `/products/${A.id}`);
await api("DELETE", `/products/${B.id}`);
await api("DELETE", `/customers/${customer.id}`);
process.exit(summary() ? 0 : 1);
