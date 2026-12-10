// Payments E2E through the browser UI (isolated E2E database only).
// Completed and refunded payments are permanent financial records, so the
// orders used here cannot be deleted afterwards; `e2e\backend.py --reset` clears them.
import { check, launch, summary } from "./cdp.mjs";
import { api, apiAs, tag } from "./api.mjs";

const T = tag();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const FORM = "form[aria-label='Record payment']";
const dialogText = () => b.eval("document.querySelector('[role=dialog]')?.innerText ?? ''");
const testid = (id) => b.eval(`document.querySelector('[data-testid=${id}]')?.innerText ?? ''`);
const paymentsFor = async (orderId) => (await api("GET", `/payments?order_id=${orderId}`)).body.data;
const orderOf = async (orderId) => (await api("GET", `/orders/${orderId}`)).body.data;
const summaryIs = (paid, pending, balance, status) =>
  b.waitFor(
    `(() => { const q = (id) => document.querySelector('[data-testid=' + id + ']')?.innerText;
      return q('order-amount-paid') === ${JSON.stringify(paid)} && q('order-amount-pending') === ${JSON.stringify(pending)}
        && q('order-balance-due') === ${JSON.stringify(balance)} && q('order-payment-status') === ${JSON.stringify(status)}; })()`,
    10000,
    `summary ${paid}/${pending}/${balance}/${status}`,
  );
const rowFor = (ref) => `[...document.querySelectorAll('[data-testid=payment-row]')].find(r => r.innerText.includes(${JSON.stringify(ref)}))`;
const openRecord = async () => {
  await b.waitFor("[...document.querySelectorAll('[role=dialog] button')].some(e => e.innerText.trim() === 'Record payment')", 10000);
  await b.clickText("Record payment", "document.querySelector('[role=dialog]')");
  return b.waitFor(`document.querySelector("${FORM} #payment-amount")`, 5000);
};
const confirmAction = async (label, ref) => {
  await b.click(`button[aria-label='${label} ${ref}']`);
  await b.waitFor("document.querySelector('[role=alertdialog]')", 5000);
  await b.clickText(`Confirm ${label.toLowerCase()}`, "document.querySelector('[role=alertdialog]')");
};

// Fixtures through the API: one order of 4 x 25.00 = 100.00 and one of 20.00.
const customer = (await api("POST", "/customers", { customer_code: `E2E-PC-${T}`, customer_type: "BUSINESS", company_name: `Payment Buyer ${T}` })).body.data;
const product = (await api("POST", "/products", { product_code: `E2E-PP-${T}`, name: `Paid Item ${T}`, unit_price: "25.00", cost_price: "10.00", quantity_on_hand: 50 })).body.data;
const newOrder = async (qty, price) =>
  (await api("POST", "/orders", { customer_id: customer.id, items: [{ product_id: product.id, quantity: qty, unit_price: price }], shipping_address: "5 Payment Lane", billing_address: "5 Payment Lane" })).body.data;
const order = await newOrder(4, "25.00");
const small = await newOrder(1, "20.00");
const REF1 = `E2E-PAY-${T}-1`;

const b = await launch();
try {
  check("fixtures created", Boolean(customer?.id && product?.id && order?.id && small?.id) && order.total_amount === 100);
  check("new order starts unpaid in the API", order.payment_status === "UNPAID" && order.balance_due === 100 && order.amount_paid === 0);
  check("admin signs in", await b.login("admin"));

  console.log("== Orders list payment column ==");
  await b.goto("/orders");
  check("orders list shows Unpaid", await b.waitFor(`[...document.querySelectorAll('tbody tr')].some(r => r.innerText.includes(${JSON.stringify(order.order_number)}) && r.innerText.includes('Unpaid'))`, 20000));

  console.log("== Order details summary ==");
  await b.goto(`/orders?view=${order.id}`);
  check("details open", await b.waitFor(`document.querySelector('[role=dialog]')?.innerText.includes(${JSON.stringify(order.order_number)})`, 20000));
  check("summary starts unpaid", await summaryIs("$0.00", "$0.00", "$100.00", "Unpaid"));
  check("empty payments state", await b.waitFor("document.querySelector('[role=dialog]')?.innerText.includes('No payments recorded for this order.')", 10000));

  console.log("== Client-side validation ==");
  check("record form opens", await openRecord());
  check("amount defaults to the open balance", (await b.eval("document.querySelector('#payment-amount').value")) === "100.00");
  const submit = () => b.click(`${FORM} button[type=submit]`);
  await b.fill("#payment-amount", "0");
  await submit();
  await sleep(300);
  check("zero amount rejected", (await dialogText()).includes("Enter a positive amount with at most 2 decimals."));
  await b.fill("#payment-amount", "10.005");
  await submit();
  await sleep(300);
  check("3-decimal amount rejected", (await dialogText()).includes("Enter a positive amount with at most 2 decimals."));
  await b.fill("#payment-amount", "150");
  await submit();
  await sleep(300);
  check("amount above balance rejected", (await dialogText()).includes("At most $100.00 can be recorded."));
  await b.fill("#payment-amount", "40");
  await b.fill("#payment-payment_reference", "ab");
  await submit();
  await sleep(300);
  check("short reference rejected", (await dialogText()).includes("Use 3 to 100 characters."));
  check("invalid form sends no request", (await paymentsFor(order.id)).length === 0);

  console.log("== Record a completed payment (double submit guarded) ==");
  await b.fill("#payment-payment_reference", REF1);
  await b.fill("#payment-payment_method", "CARD");
  await b.eval(`(() => { const f = document.querySelector("${FORM}"); const btn = f.querySelector('button[type=submit]'); btn.click(); btn.click(); f.requestSubmit(); return true; })()`);
  check("record shows success", await b.waitFor(`document.body.innerText.includes('Payment ${REF1} of $40.00 recorded.')`, 15000));
  await sleep(800);
  let stored = await paymentsFor(order.id);
  check("exactly one payment stored despite repeated submits", stored.length === 1, `found ${stored.length}`);
  check("stored payment matches the form", stored[0]?.payment_reference === REF1 && stored[0].amount === 40 && stored[0].payment_status === "COMPLETED" && stored[0].payment_method === "CARD");
  check("summary updates to partially paid", await summaryIs("$40.00", "$0.00", "$60.00", "Partially paid"));
  check("payment row listed", await b.waitFor(`${rowFor(REF1)}?.innerText.includes('Completed')`, 5000));

  console.log("== Pending payment with generated reference ==");
  await openRecord();
  check("amount defaults to the remaining balance", (await b.eval("document.querySelector('#payment-amount').value")) === "60.00");
  await b.fill("#payment-amount", "30");
  await b.fill("#payment-payment_status", "PENDING");
  await b.fill("#payment-payment_method", "BANK_TRANSFER");
  await submit();
  check("pending payment recorded", await b.waitFor("document.body.innerText.includes('of $30.00 recorded.')", 15000));
  stored = await paymentsFor(order.id);
  const pending = stored.find((p) => p.payment_status === "PENDING");
  check("reference generated by the server", /^PAY-\d{8}-[0-9A-F]{8}$/.test(pending?.payment_reference ?? ""), pending?.payment_reference);
  check("pending is reserved but not paid", await summaryIs("$40.00", "$30.00", "$60.00", "Partially paid"));

  console.log("== Backend conflicts shown in the form ==");
  await openRecord();
  check("available amount excludes pending payments", (await b.eval("document.querySelector('#payment-amount').value")) === "30.00");
  await b.fill("#payment-amount", "5");
  await b.fill("#payment-payment_reference", REF1);
  await submit();
  check("duplicate reference reported on the field", await b.waitFor("document.querySelector('#payment-payment_reference-msg')?.innerText === 'Payment reference already exists'", 10000));
  check("no payment stored for duplicate reference", (await paymentsFor(order.id)).length === 2);
  // Another user takes the remaining balance after this form opened.
  const racer = await api("POST", "/payments", { order_id: order.id, payment_method: "CASH", payment_status: "PENDING", amount: "30.00" });
  check("API fills the remaining balance", racer.status === 201);
  await b.fill("#payment-payment_reference", "");
  await b.fill("#payment-amount", "30");
  await submit();
  check("stale form shows the server's balance error", await b.waitFor("document.querySelector('[role=dialog]')?.innerText.includes(\"Payment exceeds the order's outstanding balance\")", 10000));
  await b.clickText("Cancel", `document.querySelector("${FORM}")`);
  await b.waitFor(`!document.querySelector("${FORM}")`, 5000);

  console.log("== Status changes ==");
  // The racing payment is only visible after a reload of the details.
  await b.goto(`/orders?view=${order.id}`);
  check("details show three payments", await b.waitFor("document.querySelectorAll('[data-testid=payment-row]').length === 3", 15000));
  check("no record button once the balance is reserved", !(await dialogText()).includes("Record payment"));
  await confirmAction("Mark failed", racer.body.data.payment_reference);
  check("pending payment marked failed", await b.waitFor(`${rowFor(racer.body.data.payment_reference)}?.innerText.includes('Failed')`, 10000));
  check("failed payment frees its reservation", await summaryIs("$40.00", "$30.00", "$60.00", "Partially paid"));
  await confirmAction("Delete", racer.body.data.payment_reference);
  check("failed payment deleted", await b.waitFor("document.querySelectorAll('[data-testid=payment-row]').length === 2", 10000));
  check("deleted payment gone in backend (404)", (await api("GET", `/payments/${racer.body.data.id}`)).status === 404);
  await confirmAction("Mark completed", pending.payment_reference);
  check("pending payment completed", await summaryIs("$70.00", "$0.00", "$30.00", "Partially paid"));
  check("completed payment cannot be deleted from the UI", !(await b.eval(`Boolean(document.querySelector("button[aria-label='Delete ${REF1}']"))`)));
  await confirmAction("Refund", REF1);
  check("refund shows success", await b.waitFor(`document.body.innerText.includes('Payment ${REF1} is now refunded.')`, 10000));
  check("refund reduces amount paid", await summaryIs("$30.00", "$0.00", "$70.00", "Partially paid"));
  check("refunded payment has no further actions", !(await b.eval(`Boolean(document.querySelector("button[aria-label='Refund ${REF1}']"))`)));

  console.log("== Paid in full ==");
  await openRecord();
  await submit(); // defaults to the full remaining 70.00
  check("final payment recorded", await b.waitFor("document.body.innerText.includes('of $70.00 recorded.')", 15000));
  check("order is paid", await summaryIs("$100.00", "$0.00", "$0.00", "Paid"));
  check("record button hidden when fully paid", await b.waitFor("![...document.querySelectorAll('[role=dialog] button')].some(e => e.innerText.trim() === 'Record payment')", 5000));
  const after = await orderOf(order.id);
  check("API agrees: paid in full", after.payment_status === "PAID" && after.amount_paid === 100 && after.balance_due === 0);
  await b.click("[role=dialog] button[aria-label=Close]");
  await b.waitFor("!document.querySelector('[role=dialog]')", 5000);
  check("orders list refreshed to Paid", await b.waitFor(`[...document.querySelectorAll('tbody tr')].some(r => r.innerText.includes(${JSON.stringify(order.order_number)}) && r.innerText.includes('Paid') && !r.innerText.includes('Unpaid'))`, 10000));

  console.log("== Order with payments cannot be deleted ==");
  await b.click(`button[aria-label='Delete ${order.order_number}']`);
  await b.waitFor("document.querySelector('[role=dialog]')", 5000);
  await b.clickText("Delete order", "document.querySelector('[role=dialog]')");
  check("delete refused with a clear message", await b.waitFor("document.querySelector('[role=dialog]')?.innerText.includes('Order has payments and cannot be deleted')", 10000));
  check("order still exists", (await api("GET", `/orders/${order.id}`)).status === 200);
  await b.clickText("Cancel", "document.querySelector('[role=dialog]')");

  console.log("== Payments register ==");
  await b.goto("/payments");
  check("register lists the order's payments", await b.waitFor(`document.body.innerText.includes(${JSON.stringify(REF1)}) && document.body.innerText.includes('Refunded')`, 20000));
  check("register count matches API", (await b.text()).includes(`${(await api("GET", "/payments")).body.data.length} payment`));
  await b.fill("input[aria-label='Search payments']", REF1);
  check("search by reference", await b.waitFor("document.querySelectorAll('tbody tr').length === 1", 5000));
  await b.fill("input[aria-label='Search payments']", "zzz-no-match");
  check("no-match empty state", await b.waitFor("document.body.innerText.includes('No matching payments')", 5000));
  await b.fill("input[aria-label='Search payments']", REF1);
  await b.waitFor("document.querySelectorAll('tbody tr').length === 1", 5000);
  await b.clickText(order.order_number, "document.querySelector('tbody')");
  check("order link opens the order details", await b.waitFor(`location.pathname === '/orders' && document.querySelector('[role=dialog]')?.innerText.includes(${JSON.stringify(order.order_number)})`, 20000));

  check("no browser console errors", b.consoleErrors.length === 0, b.consoleErrors.slice(0, 3).join(" | "));
} finally {
  await b.close();
}

console.log("== Role-based payment controls ==");
for (const [role, canRecord, canUpdate, canDelete] of [["sales", true, true, false], ["analyst", false, false, false]]) {
  const p = await apiAs("admin", "POST", "/payments", { order_id: small.id, payment_method: "CASH", payment_status: "PENDING", amount: "5.00" });
  const rb = await launch();
  try {
    check(`${role} signs in`, await rb.login(role));
    await rb.goto(`/orders?view=${small.id}`);
    await rb.waitFor(`document.querySelectorAll('[data-testid=payment-row]').length > 0`, 20000);
    await sleep(500);
    const has = (sel) => rb.eval(`Boolean(document.querySelector(${JSON.stringify(sel)}))`);
    const text = await rb.eval("document.querySelector('[role=dialog]')?.innerText ?? ''");
    check(`${role}: record button ${canRecord ? "shown" : "hidden"}`, text.includes("Record payment") === canRecord);
    check(`${role}: status actions ${canUpdate ? "shown" : "hidden"}`, (await has(`button[aria-label='Mark completed ${p.body.data.payment_reference}']`)) === canUpdate);
    check(`${role}: delete ${canDelete ? "shown" : "hidden"}`, (await has(`button[aria-label='Delete ${p.body.data.payment_reference}']`)) === canDelete);
    check(`${role}: no browser console errors`, rb.consoleErrors.length === 0, rb.consoleErrors.slice(0, 3).join(" | "));
  } finally {
    await rb.close();
  }
  check(`${role}: backend refuses payment delete (403)`, (await apiAs(role, "DELETE", `/payments/${p.body.data.id}`)).status === 403);
  if (!canRecord) check(`${role}: backend refuses recording a payment (403)`, (await apiAs(role, "POST", "/payments", { order_id: small.id, payment_method: "CASH", amount: "1.00" })).status === 403);
  await api("DELETE", `/payments/${p.body.data.id}`);
}

// Remove what can be removed; completed and refunded payments are permanent.
for (const o of [order, small]) {
  for (const p of await paymentsFor(o.id)) if (["PENDING", "FAILED", "CANCELLED"].includes(p.payment_status)) await api("DELETE", `/payments/${p.id}`);
}
await api("DELETE", `/orders/${small.id}`);
process.exit(summary() ? 0 : 1);
