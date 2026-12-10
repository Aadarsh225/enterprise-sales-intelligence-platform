// Product management E2E through the browser UI.
import { check, launch, summary } from "./cdp.mjs";
import { api, tag } from "./api.mjs";

const T = tag();
const CODE = `E2E-P-${T}`;
const SKU = `SKU-${T}`;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const b = await launch();
const dialogText = () => b.eval("document.querySelector('[role=dialog]')?.innerText ?? ''");
const submitDialog = () => b.click("[role=dialog] button[type=submit]");
const closeDialog = async () => { await b.click("[role=dialog] button[aria-label=Close]"); await b.waitFor("!document.querySelector('[role=dialog]')", 5000); };
// The form opens once categories and suppliers have loaded; retry the click until it does.
const openNew = async () => {
  for (let i = 0; i < 10; i++) {
    await b.clickText("New product");
    if (await b.waitFor("document.querySelector('#product-product_code')", 1500).catch(() => false)) return true;
  }
  return false;
};
const waitDialog = (text, ms = 10000) => b.waitFor(`document.querySelector('[role=dialog]')?.innerText.includes(${JSON.stringify(text)})`, ms);
const fillValid = async (code, sku) => {
  await b.fill("#product-product_code", code);
  await b.fill("#product-name", "E2E Label Printer");
  await b.fill("#product-sku", sku);
  await b.fill("#product-unit_price", "129.99");
  await b.fill("#product-cost_price", "80.50");
  await b.fill("#product-quantity_on_hand", "12");
};

// A category that exists when the form loads but is deleted before submitting.
const ghost = (await api("POST", "/categories", { name: `E2E Ghost ${T}` })).body.data;

try {
  check("ghost category created", Boolean(ghost?.id));
  check("admin signs in", await b.login("admin"));
  await b.goto("/products");
  check("product list loads", await b.waitFor("document.querySelector('table') || document.body.innerText.includes('No products yet')", 20000));
  const before = (await api("GET", "/products")).body.data.length;

  console.log("== Client-side validation ==");
  await openNew();
  await b.fill("#product-quantity_on_hand", "");
  await submitDialog();
  await sleep(300);
  let t = await dialogText();
  check("required fields are enforced", t.includes("Product code is required.") && t.includes("Name is required.") && t.includes("Unit price is required."));
  await b.fill("#product-unit_price", "1.005");
  await b.fill("#product-cost_price", "0");
  await b.fill("#product-quantity_on_hand", "-1");
  await b.fill("#product-category_id", "not-a-uuid"); // not one of the options
  await submitDialog();
  await sleep(300);
  t = await dialogText();
  check("3-decimal price rejected", t.includes("Enter an amount with at most 2 decimal places."));
  check("zero cost rejected", t.includes("Cost price must be greater than 0."));
  check("negative stock rejected", t.includes("Enter a whole number of 0 or more."));
  check("forged category id cannot be selected", (await b.eval("document.querySelector('#product-category_id').value")) === "");
  check("invalid form sends no request", (await api("GET", "/products")).body.data.length === before);

  console.log("== Unknown category (backend 404) ==");
  await fillValid(CODE, SKU);
  await b.fill("#product-category_id", ghost.id);
  check("category picker offers the category", (await b.eval("document.querySelector('#product-category_id').value")) === ghost.id);
  await api("DELETE", `/categories/${ghost.id}`);
  await submitDialog();
  check("unknown category shown on the field", await waitDialog("Category not found"));
  check("nothing stored for unknown category", !(await api("GET", "/products")).body.data.some((p) => p.product_code === CODE));

  console.log("== Create ==");
  await b.fill("#product-category_id", "");
  await submitDialog();
  check("create shows success", await b.waitFor(`document.body.innerText.includes('Product ${CODE} created.')`, 15000));
  check("new product appears in list", await b.waitFor(`[...document.querySelectorAll('tbody tr')].some(r => r.innerText.includes(${JSON.stringify(CODE)}) && r.innerText.includes('$129.99'))`, 10000));
  const created = (await api("GET", "/products")).body.data.find((p) => p.product_code === CODE);
  check("stored with exact prices and stock", created?.unit_price === 129.99 && created?.cost_price === 80.5 && created?.quantity_on_hand === 12 && created?.sku === SKU);

  console.log("== Duplicates ==");
  await openNew();
  await fillValid(CODE, `OTHER-${T}`);
  await submitDialog();
  check("duplicate product code -> field error", await waitDialog("Product code already exists"));
  await b.fill("#product-product_code", `${CODE}-2`);
  await b.fill("#product-sku", SKU);
  await submitDialog();
  check("duplicate SKU -> field error", await waitDialog("SKU already exists"));
  check("no duplicate stored", (await api("GET", "/products")).body.data.filter((p) => p.sku === SKU).length === 1);
  await closeDialog();

  console.log("== Details ==");
  await b.click(`button[aria-label='View ${CODE}']`);
  check("details load from GET /products/{id}", await waitDialog(created.id));
  t = await dialogText();
  check("details show prices, stock and SKU", t.includes("$129.99") && t.includes("$80.50") && t.includes("12") && t.includes(SKU));
  await closeDialog();

  console.log("== Edit ==");
  await b.click(`button[aria-label='Edit ${CODE}']`);
  await b.waitFor("document.querySelector('#product-unit_price')?.value === '129.99'", 5000);
  check("edit form is pre-filled", (await b.eval("document.querySelector('#product-cost_price').value")) === "80.50");
  await b.fill("#product-unit_price", "119.50");
  await b.fill("#product-quantity_on_hand", "30");
  await submitDialog();
  check("edit shows success", await b.waitFor(`document.body.innerText.includes('Product ${CODE} updated.')`, 15000));
  const updated = (await api("GET", `/products/${created.id}`)).body.data;
  check("update persisted (price and stock)", updated.unit_price === 119.5 && updated.quantity_on_hand === 30);
  check("list shows updated price", await b.waitFor(`[...document.querySelectorAll('tbody tr')].some(r => r.innerText.includes(${JSON.stringify(CODE)}) && r.innerText.includes('$119.50'))`, 10000));

  console.log("== Delete blocked by an order ==");
  const customer = (await api("POST", "/customers", { customer_code: `E2E-PC-${T}`, customer_type: "BUSINESS", company_name: "Product Test Buyer" })).body.data;
  const order = (await api("POST", "/orders", { customer_id: customer.id, items: [{ product_id: created.id, quantity: 1, unit_price: "119.50" }], shipping_address: "1 Test Lane", billing_address: "1 Test Lane" })).body.data;
  await b.click(`button[aria-label='Delete ${CODE}']`);
  await b.waitFor("document.querySelector('[role=dialog]')", 5000);
  await b.clickText("Delete product", "document.querySelector('[role=dialog]')");
  check("409 explained in the dialog", await waitDialog("Product is used in existing orders and cannot be deleted"));
  check("product still exists", (await api("GET", `/products/${created.id}`)).status === 200);
  await b.clickText("Cancel", "document.querySelector('[role=dialog]')");
  await api("DELETE", `/orders/${order.id}`);
  await api("DELETE", `/customers/${customer.id}`);

  console.log("== Delete ==");
  await b.click(`button[aria-label='Delete ${CODE}']`);
  await b.waitFor("document.querySelector('[role=dialog]')", 5000);
  await b.clickText("Delete product", "document.querySelector('[role=dialog]')");
  check("delete shows success", await b.waitFor(`document.body.innerText.includes('Product ${CODE} deleted.')`, 15000));
  check("row removed", await b.waitFor(`![...document.querySelectorAll('tbody tr')].some(r => r.innerText.includes(${JSON.stringify(CODE)}))`, 10000));
  check("product deleted in backend (404)", (await api("GET", `/products/${created.id}`)).status === 404);

  check("no browser console errors", b.consoleErrors.length === 0, b.consoleErrors.slice(0, 3).join(" | "));
} finally {
  await b.close();
}
process.exit(summary() ? 0 : 1);
