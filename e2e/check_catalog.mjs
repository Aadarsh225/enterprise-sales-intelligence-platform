// Catalogue E2E: categories and suppliers through the browser UI, their use in the
// product form, delete protection, and role-based controls. Isolated E2E DB only.
import { check, launch, summary } from "./cdp.mjs";
import { api, apiAs, tag } from "./api.mjs";

const T = tag();
const CAT = `E2E Cat ${T}`;
const SUP = `E2E-S-${T}`;
const PROD = `E2E-CP-${T}`;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const dialogText = (b) => b.eval("document.querySelector('[role=dialog]')?.innerText ?? ''");
const waitDialog = (b, text, ms = 10000) => b.waitFor(`document.querySelector('[role=dialog]')?.innerText.includes(${JSON.stringify(text)})`, ms);
const rowWith = (text) => `[...document.querySelectorAll('tbody tr')].find(r => r.innerText.includes(${JSON.stringify(text)}))`;
const openForm = async (b, label, field) => {
  await b.waitFor(`[...document.querySelectorAll('button')].some(e => e.innerText.trim() === ${JSON.stringify(label)} && !e.disabled)`, 15000);
  for (let i = 0; i < 10; i++) {
    await b.clickText(label);
    if (await b.waitFor(`!!document.querySelector(${JSON.stringify(field)})`, 1500).catch(() => false)) return true;
  }
  return false;
};

let categoryId = null;
let supplierId = null;
let productId = null;

try {
  const b = await launch();
  try {
    check("admin signs in", await b.login("admin"));

    console.log("== Categories ==");
    await b.goto("/categories");
    check("categories page loads", await b.waitFor("document.querySelector('table') || document.body.innerText.includes('No categories yet')", 20000));
    check("new category form opens", await openForm(b, "New category", "#category-name"));
    await b.fill("#category-name", "x");
    await b.click("[role=dialog] button[type=submit]");
    check("short name rejected in the form", await waitDialog(b, "Use 2 to 100 characters."));
    await b.fill("#category-name", CAT);
    await b.fill("#category-description", "Created by the catalogue E2E check");
    await b.click("[role=dialog] button[type=submit]");
    check("category created", await b.waitFor(`document.body.innerText.includes('Category ${CAT} created.')`, 15000));
    categoryId = (await api("GET", "/categories")).body.data.find((c) => c.name === CAT)?.id;
    check("category stored", Boolean(categoryId));

    check("duplicate form opens", await openForm(b, "New category", "#category-name"));
    await b.fill("#category-name", CAT.toUpperCase());
    await b.click("[role=dialog] button[type=submit]");
    check("case-insensitive duplicate shown on the field", await waitDialog(b, "Category name already exists"));
    await b.click("[role=dialog] button[aria-label=Close]");

    console.log("== Suppliers ==");
    await b.goto("/suppliers");
    check("suppliers page loads", await b.waitFor("document.querySelector('table') || document.body.innerText.includes('No suppliers yet')", 20000));
    check("new supplier form opens", await openForm(b, "New supplier", "#supplier-supplier_code"));
    await b.fill("#supplier-supplier_code", SUP);
    await b.fill("#supplier-name", "E2E Parts Ltd");
    await b.fill("#supplier-email", "not-an-email");
    await b.click("[role=dialog] button[type=submit]");
    check("invalid email rejected in the form", await waitDialog(b, "Enter a valid email address."));
    await b.fill("#supplier-email", "parts@e2e.example.com");
    await b.fill("#supplier-city", "Springfield");
    await b.click("[role=dialog] button[type=submit]");
    check("supplier created", await b.waitFor(`document.body.innerText.includes('Supplier ${SUP} created.')`, 15000));
    supplierId = (await api("GET", "/suppliers")).body.data.find((s) => s.supplier_code === SUP)?.id;
    check("supplier stored with email", (await api("GET", `/suppliers/${supplierId}`)).body.data?.email === "parts@e2e.example.com");

    await b.click(`button[aria-label='Edit ${SUP}']`);
    await b.waitFor("document.querySelector('#supplier-name')?.value === 'E2E Parts Ltd'", 5000);
    await b.fill("#supplier-name", "E2E Parts International");
    await b.click("[role=dialog] button[type=submit]");
    check("supplier updated", await b.waitFor(`document.body.innerText.includes('Supplier ${SUP} updated.')`, 15000));
    check("list shows new name", await b.waitFor(`${rowWith(SUP)}?.innerText.includes('E2E Parts International') ?? false`, 10000));

    console.log("== Product uses the catalogue ==");
    await b.goto("/products");
    check("product form opens", await openForm(b, "New product", "#product-product_code"));
    check("category picker lists the new category", await b.eval(`[...document.querySelectorAll('#product-category_id option')].some(o => o.value === ${JSON.stringify(categoryId)})`));
    await b.fill("#product-product_code", PROD);
    await b.fill("#product-name", "Catalogue Linked Item");
    await b.fill("#product-unit_price", "15.00");
    await b.fill("#product-cost_price", "9.00");
    await b.fill("#product-quantity_on_hand", "3");
    await b.fill("#product-category_id", categoryId);
    await b.fill("#product-supplier_id", supplierId);
    await b.click("[role=dialog] button[type=submit]");
    check("product created", await b.waitFor(`document.body.innerText.includes('Product ${PROD} created.')`, 15000));
    const product = (await api("GET", "/products")).body.data.find((p) => p.product_code === PROD);
    productId = product?.id;
    check("product stored with category and supplier", product?.category_id === categoryId && product?.supplier_id === supplierId);
    check("product row shows the category name", await b.waitFor(`${rowWith(PROD)}?.innerText.includes(${JSON.stringify(CAT)}) ?? false`, 10000));
    await b.click(`button[aria-label='View ${PROD}']`);
    check("details show category and supplier names", await waitDialog(b, "E2E Parts International") && (await dialogText(b)).includes(CAT));
    await b.click("[role=dialog] button[aria-label=Close]");

    console.log("== Delete protection ==");
    await b.goto("/categories");
    await b.waitFor(`!!(${rowWith(CAT)})`, 20000);
    check("category shows 1 product", await b.eval(`${rowWith(CAT)}.innerText.split('\\t')[2]?.trim() === '1'`));
    await b.click(`button[aria-label='Delete ${CAT}']`);
    await b.waitFor("document.querySelector('[role=dialog]')", 5000);
    await b.clickText("Delete category", "document.querySelector('[role=dialog]')");
    check("in-use category cannot be deleted (409 shown)", await waitDialog(b, "Category is assigned to products and cannot be deleted"));
    await b.clickText("Cancel", "document.querySelector('[role=dialog]')");

    await api("DELETE", `/products/${productId}`);
    productId = null;
    await b.clickText("Refresh");
    await sleep(800);
    await b.click(`button[aria-label='Delete ${CAT}']`);
    await b.waitFor("document.querySelector('[role=dialog]')", 5000);
    await b.clickText("Delete category", "document.querySelector('[role=dialog]')");
    check("unused category deleted", await b.waitFor(`document.body.innerText.includes('Category ${CAT} deleted.')`, 15000));
    check("category gone in backend (404)", (await api("GET", `/categories/${categoryId}`)).status === 404);
    categoryId = null;

    check("no browser console errors (admin)", b.consoleErrors.length === 0, b.consoleErrors.slice(0, 3).join(" | "));
  } finally {
    await b.close();
  }

  console.log("== Role-based controls ==");
  const EXPECTED = { manager: "CRU", sales: "R", analyst: "R" };
  for (const [role, allowed] of Object.entries(EXPECTED)) {
    const r = await launch();
    try {
      check(`${role}: signs in`, await r.login(role));
      await r.goto("/suppliers");
      check(`${role}: suppliers list loads`, await r.waitFor(`!!document.querySelector("button[aria-label='Edit ${SUP}']") || !!(${rowWith(SUP)})`, 20000));
      await sleep(300);
      const newBtn = await r.eval("[...document.querySelectorAll('button')].some(e => e.innerText.trim() === 'New supplier')");
      check(`${role}: create ${allowed.includes("C") ? "shown" : "hidden"}`, newBtn === allowed.includes("C"));
      check(`${role}: edit ${allowed.includes("U") ? "shown" : "hidden"}`, (await r.eval(`!!document.querySelector("button[aria-label='Edit ${SUP}']")`)) === allowed.includes("U"));
      check(`${role}: delete hidden`, !(await r.eval(`!!document.querySelector("button[aria-label='Delete ${SUP}']")`)));
      check(`${role}: API refuses supplier delete (403)`, (await apiAs(role, "DELETE", `/suppliers/${supplierId}`)).status === 403);
      if (!allowed.includes("C")) {
        const forged = await r.eval(`fetch('/api/backend/categories', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: 'Forged ${T}' }) }).then(x => x.status)`);
        check(`${role}: forged category create refused (403)`, forged === 403, String(forged));
      }
      check(`${role}: no browser console errors`, r.consoleErrors.length === 0, r.consoleErrors.slice(0, 3).join(" | "));
    } finally {
      await r.close();
    }
  }
  check("no forged category stored", !(await api("GET", "/categories")).body.data.some((c) => c.name === `Forged ${T}`));
} finally {
  if (productId) await api("DELETE", `/products/${productId}`);
  if (categoryId) await api("DELETE", `/categories/${categoryId}`);
  if (supplierId) await api("DELETE", `/suppliers/${supplierId}`);
}
process.exit(summary() ? 0 : 1);
