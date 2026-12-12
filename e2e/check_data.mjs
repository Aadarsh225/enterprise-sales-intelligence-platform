// CSV data import and the data-quality report, through the browser UI
// (isolated E2E database only).
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { check, launch, summary } from "./cdp.mjs";
import { api, apiAs, tag } from "./api.mjs";

const T = tag();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const dir = mkdtempSync(join(tmpdir(), "nexa-csv-"));
const csv = (name, text) => {
  const path = join(dir, name);
  writeFileSync(path, text, "utf8");
  return path;
};

const CATEGORY = `E2E Import Cat ${T}`;
const category = (await api("POST", "/categories", { name: CATEGORY })).body.data;
const noContact = (await api("POST", "/customers", { customer_code: `E2E-DQ-${T}`, customer_type: "BUSINESS", company_name: `No Contact ${T}` })).body.data;

const customersFile = csv(
  `customers-${T}.csv`,
  `customer_code,customer_type,company_name,email\n` +
    `E2E-IC1-${T},business,Imported One ${T},one.${T.toLowerCase()}@example.com\n` +
    `E2E-IC2-${T},INDIVIDUAL,,\n` +
    `X,ROBOT,,not-an-email\n`,
);
const productsFile = csv(
  `products-${T}.csv`,
  `product_code,name,unit_price,cost_price,category,quantity_on_hand\n` +
    `E2E-IP1-${T},Imported Item ${T},12.50,5,${CATEGORY},7\n` +
    `E2E-IP2-${T},Second Item ${T},3,1,,\n`,
);
const badFile = csv(`bad-${T}.csv`, "customer_code,customer_type,shoe_size\nA,B,9\n");

async function upload(b, path) {
  const { root } = await b.send("DOM.getDocument");
  const { nodeId } = await b.send("DOM.querySelector", { nodeId: root.nodeId, selector: "#import-file" });
  await b.send("DOM.setFileInputFiles", { nodeId, files: [path] });
  // Let the page read the file.
  await sleep(300);
}
const text = (b, testId) => b.eval(`document.querySelector('[data-testid=${testId}]')?.innerText ?? ''`);
const clickButton = (b, prefix) =>
  b.eval(`(() => { const el = [...document.querySelectorAll('button')].find(e => e.innerText.trim().startsWith(${JSON.stringify(prefix)}) && !e.disabled); el?.click(); return Boolean(el); })()`);

const b = await launch();
try {
  check("fixtures created", Boolean(category?.id && noContact?.id));
  check("admin signs in", await b.login("admin"));
  const links = await b.eval("[...document.querySelectorAll('nav[aria-label=\"Main navigation\"] a')].map(a => a.getAttribute('href'))");
  check("admin sidebar shows data pages", links.includes("/data-import") && links.includes("/data-quality"), JSON.stringify(links));

  console.log("== Customers import ==");
  await b.goto("/data-import");
  await b.hydrated("#import-file");
  check("Validate disabled without a file", await b.eval("[...document.querySelectorAll('button')].find(e => e.innerText.trim() === 'Validate')?.disabled === true"));
  await upload(b, customersFile);
  await clickButton(b, "Validate");
  check("validation result shown", await b.waitFor("document.querySelector('[data-testid=import-status]')?.innerText === 'Validated'", 15000));
  check("counts: 3 rows, 2 valid, 1 rejected", (await text(b, "import-total")) === "3" && (await text(b, "import-valid")) === "2" && (await text(b, "import-rejected")) === "1");
  const errors = await b.eval("[...document.querySelectorAll('[data-testid=import-error]')].map(r => r.innerText)");
  check("row errors name line 4", errors.length >= 3 && errors.every((e) => e.startsWith("4")), JSON.stringify(errors));
  check("nothing written by validation", !(await api("GET", `/customers?search=E2E-IC1-${T}`)).body.data.length);
  check("full import not offered while rows fail", !(await b.eval("[...document.querySelectorAll('button')].some(e => /^Import 2 rows?$/.test(e.innerText.trim()))")));
  await clickButton(b, "Import 2 valid rows");
  check("valid rows imported", await b.waitFor("document.querySelector('[data-testid=import-status]')?.innerText === 'Imported'", 15000));
  check("imported count 2", (await text(b, "import-imported")) === "2");
  const imported = (await api("GET", `/customers?search=E2E-IC`)).body.data.filter((c) => c.customer_code.endsWith(T));
  check("customers stored", imported.length === 2 && imported.some((c) => c.customer_type === "BUSINESS" && c.email === `one.${T.toLowerCase()}@example.com`));
  check("history lists both runs", await b.waitFor(`[...document.querySelectorAll('[data-testid=import-row]')].filter(r => r.innerText.includes('customers-${T}.csv')).length === 2`, 10000));

  console.log("== Products import ==");
  await b.fill("select[aria-label='Records to import']", "products");
  await upload(b, productsFile);
  await clickButton(b, "Validate");
  check("products validated cleanly", await b.waitFor("document.querySelector('[data-testid=import-status]')?.innerText === 'Validated' && document.querySelector('[data-testid=import-rejected]')?.innerText === '0'", 15000));
  check("import offered for every row", await clickButton(b, "Import 2 rows"));
  check("products imported", await b.waitFor("document.querySelector('[data-testid=import-status]')?.innerText === 'Imported'", 15000));
  const products = (await api("GET", `/products?search=${T}`)).body.data;
  const item = products.find((p) => p.product_code === `E2E-IP1-${T}`);
  check("product stored with category and stock", item?.category_id === category.id && item.quantity_on_hand === 7 && item.unit_price === 12.5);
  const ledger = (await api("GET", `/inventory/movements?product_id=${item?.id}`)).body.data;
  check("opening stock in the ledger", ledger.length === 1 && ledger[0].notes === "Opening stock (CSV import)");

  console.log("== Unusable file ==");
  await b.fill("select[aria-label='Records to import']", "customers");
  await upload(b, badFile);
  await clickButton(b, "Validate");
  check("file-level error shown", await b.waitFor("document.body.innerText.includes('Unknown column(s): shoe_size')", 10000));

  console.log("== Data quality ==");
  await b.goto("/data-quality");
  check("report loads", await b.waitFor("document.querySelectorAll('[data-testid=quality-check]').length >= 14", 20000));
  const contact = `document.querySelector('[data-check=customers_without_contact]')`;
  check("customer without contact flagged", (await b.eval(`${contact}?.dataset.passed`)) === "false");
  const report = (await api("GET", "/data-quality")).body.data;
  const apiContact = report.checks.find((c) => c.id === "customers_without_contact");
  // Other suites leave customers without contact details, so ours need not be among the five samples.
  const uiCount = await b.eval(`${contact}?.querySelector('[data-testid=quality-count]')?.innerText`);
  const uiSamples = await b.eval(`[...(${contact}?.querySelectorAll('ul li:not(.list-none)') ?? [])].map(li => li.innerText)`);
  check(
    "count and samples match the API",
    uiCount === `${apiContact.failing.toLocaleString("en-US")} of ${apiContact.examined.toLocaleString("en-US")}` &&
      JSON.stringify(uiSamples) === JSON.stringify(apiContact.sample.map((s) => s.label)),
    `${uiCount} | ${JSON.stringify(uiSamples)}`,
  );  check("summary matches the API", (await text(b, "quality-passed")) === `${report.summary.passed}/${report.summary.checks}`);
  await b.click("#only-failing");
  check("failing-only filter hides passed checks", await b.waitFor("[...document.querySelectorAll('[data-testid=quality-check]')].every(c => c.dataset.passed === 'false')", 5000));
  check("admin: no browser console errors", b.consoleErrors.length === 0, b.consoleErrors.slice(0, 3).join(" | "));
} finally {
  await b.close();
}

console.log("== Other roles ==");
for (const [role, seesQuality, seesImport] of [["manager", true, true], ["analyst", true, false], ["sales", false, false]]) {
  const rb = await launch();
  try {
    check(`${role} signs in`, await rb.login(role));
    const links = await rb.eval("[...document.querySelectorAll('nav[aria-label=\"Main navigation\"] a')].map(a => a.getAttribute('href'))");
    check(`${role}: Data quality link ${seesQuality ? "shown" : "hidden"}`, links.includes("/data-quality") === seesQuality);
    check(`${role}: Data import link ${seesImport ? "shown" : "hidden"}`, links.includes("/data-import") === seesImport);
    if (!seesImport) {
      await rb.goto("/data-import");
      check(`${role}: import history restricted`, await rb.waitFor("document.body.innerText.includes('Access restricted')", 20000));
      const forged = await apiAs(role, "POST", "/imports/customers", { file_name: "x.csv", content: "customer_code,customer_type\nE2E-FORGED,BUSINESS\n", dry_run: false });
      check(`${role}: backend refuses imports (403)`, forged.status === 403);
    }
    if (!seesQuality) {
      await rb.goto("/data-quality");
      check(`${role}: data quality restricted`, await rb.waitFor("document.body.innerText.includes('Access restricted')", 20000));
    }
  } finally {
    await rb.close();
  }
}

for (const p of (await api("GET", `/products?search=${T}`)).body.data) await api("DELETE", `/products/${p.id}`);
for (const c of (await api("GET", `/customers?search=${T}`)).body.data) await api("DELETE", `/customers/${c.id}`);
await api("DELETE", `/customers/${noContact.id}`);
await api("DELETE", `/categories/${category.id}`);
rmSync(dir, { recursive: true, force: true });
process.exit(summary() ? 0 : 1);
