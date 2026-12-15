// Excel (.xlsx) import and customer clusters (Day 32), through the browser UI
// (isolated E2E database only). Builds real workbooks with a small zip writer,
// imports two products, then checks the clusters panel against the API.
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { crc32 } from "node:zlib";

import { check, launch, summary } from "./cdp.mjs";
import { api, apiAs, tag } from "./api.mjs";

const T = tag();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const dir = mkdtempSync(join(tmpdir(), "nexa-xlsx-"));

/** A zip archive with stored (uncompressed) entries: enough for a workbook. */
function zip(files) {
  const locals = [];
  const centrals = [];
  let offset = 0;
  for (const [name, text] of Object.entries(files)) {
    const nameBytes = Buffer.from(name, "utf8");
    const data = Buffer.from(text, "utf8");
    const crc = crc32(data);
    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0);
    local.writeUInt16LE(20, 4);
    local.writeUInt32LE(crc, 14);
    local.writeUInt32LE(data.length, 18);
    local.writeUInt32LE(data.length, 22);
    local.writeUInt16LE(nameBytes.length, 26);
    const central = Buffer.alloc(46);
    central.writeUInt32LE(0x02014b50, 0);
    central.writeUInt16LE(20, 4);
    central.writeUInt16LE(20, 6);
    central.writeUInt32LE(crc, 16);
    central.writeUInt32LE(data.length, 20);
    central.writeUInt32LE(data.length, 24);
    central.writeUInt16LE(nameBytes.length, 28);
    central.writeUInt32LE(offset, 42);
    locals.push(local, nameBytes, data);
    centrals.push(central, nameBytes);
    offset += 30 + nameBytes.length + data.length;
  }
  const directory = Buffer.concat(centrals);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(Object.keys(files).length, 8);
  end.writeUInt16LE(Object.keys(files).length, 10);
  end.writeUInt32LE(directory.length, 12);
  end.writeUInt32LE(offset, 16);
  return Buffer.concat([...locals, directory, end]);
}

const escapeXml = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const column = (i) => String.fromCharCode(65 + i);
const MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
const REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";

/** An .xlsx workbook: strings go to the shared-string table, numbers and booleans are typed cells. */
function workbook(name, rows) {
  const shared = [];
  const sheetRows = rows
    .map((row, r) => {
      const cells = row
        .map((value, c) => {
          const ref = `${column(c)}${r + 1}`;
          if (value === null || value === undefined) return "";
          if (typeof value === "boolean") return `<c r="${ref}" t="b"><v>${value ? 1 : 0}</v></c>`;
          if (typeof value === "number") return `<c r="${ref}"><v>${value}</v></c>`;
          if (!shared.includes(value)) shared.push(value);
          return `<c r="${ref}" t="s"><v>${shared.indexOf(value)}</v></c>`;
        })
        .join("");
      return `<row r="${r + 1}">${cells}</row>`;
    })
    .join("");
  const files = {
    "[Content_Types].xml": `<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>`,
    "xl/workbook.xml": `<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="${MAIN}" xmlns:r="${REL}"><sheets><sheet name="Data" sheetId="1" r:id="rId1"/></sheets></workbook>`,
    "xl/_rels/workbook.xml.rels": `<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="${REL}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>`,
    "xl/worksheets/sheet1.xml": `<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="${MAIN}"><sheetData>${sheetRows}</sheetData></worksheet>`,
    "xl/sharedStrings.xml": `<?xml version="1.0" encoding="UTF-8"?><sst xmlns="${MAIN}">${shared.map((s) => `<si><t>${escapeXml(s)}</t></si>`).join("")}</sst>`,
  };
  const path = join(dir, name);
  writeFileSync(path, zip(files));
  return path;
}

const productsBook = workbook(`products-${T}.xlsx`, [
  ["product_code", "name", "unit_price", "cost_price", "quantity_on_hand", "is_active"],
  [`E2E-XP1-${T}`, `Excel Item ${T}`, 19.99, 7, 4, true],
  [`E2E-XP2-${T}`, `Excel Other ${T}`, 0.1 + 0.2, 0.1, null, false],
]);
const badBook = workbook(`customers-${T}.xlsx`, [
  ["customer_code", "customer_type"],
  [`E2E-XC1-${T}`, "BUSINESS"],
  [`E2E-XC2-${T}`, "ROBOT"],
]);
const oldExcel = join(dir, `legacy-${T}.xls`);
writeFileSync(oldExcel, Buffer.from([0xd0, 0xcf, 0x11, 0xe0, 0, 0, 0, 0]));

async function upload(b, path) {
  const { root } = await b.send("DOM.getDocument");
  const { nodeId } = await b.send("DOM.querySelector", { nodeId: root.nodeId, selector: "#import-file" });
  await b.send("DOM.setFileInputFiles", { nodeId, files: [path] });
  await sleep(300); // let the page read the file
}
const text = (b, testId) => b.eval(`document.querySelector('[data-testid=${testId}]')?.innerText ?? ''`);
const clickButton = (b, prefix) =>
  b.eval(`(() => { const el = [...document.querySelectorAll('button')].find(e => e.innerText.trim().startsWith(${JSON.stringify(prefix)}) && !e.disabled); el?.click(); return Boolean(el); })()`);
const tableRows = (b, testId) =>
  b.eval(`[...document.querySelectorAll('[data-testid=${testId}] tbody tr')].map(r => [...r.children].map(c => c.innerText.trim()))`);
const ready = (b) => b.waitFor("document.querySelector('[data-testid=clusters-panel]')?.dataset.state === 'ready'", 30000);

const b = await launch();
try {
  check("admin signs in", await b.login("admin"));

  console.log("== Excel import ==");
  await b.goto("/data-import");
  await b.hydrated("#import-file");
  check("file picker accepts .xlsx", (await b.eval("document.querySelector('#import-file').accept")).includes(".xlsx"));
  check("page mentions Excel", (await b.text()).includes("CSV or Excel"));

  await upload(b, oldExcel);
  check(".xls refused before upload", await b.waitFor("document.body.innerText.includes('Older .xls files are not supported')", 5000));
  check("Validate stays disabled for .xls", await b.eval("[...document.querySelectorAll('button')].find(e => e.innerText.trim() === 'Validate')?.disabled === true"));

  await b.fill("select[aria-label='Records to import']", "products");
  await upload(b, productsBook);
  await clickButton(b, "Validate");
  check("workbook validated cleanly", await b.waitFor("document.querySelector('[data-testid=import-status]')?.innerText === 'Validated' && document.querySelector('[data-testid=import-rejected]')?.innerText === '0'", 15000));
  check("2 rows counted", (await text(b, "import-total")) === "2");
  check("import offered for every row", await clickButton(b, "Import 2 rows"));
  check("workbook imported", await b.waitFor("document.querySelector('[data-testid=import-status]')?.innerText === 'Imported'", 15000));
  const products = (await api("GET", `/products?search=${T}`)).body.data;
  const first = products.find((p) => p.product_code === `E2E-XP1-${T}`);
  const second = products.find((p) => p.product_code === `E2E-XP2-${T}`);
  check("numbers read as Excel shows them", first?.unit_price === 19.99 && first.quantity_on_hand === 4 && second?.unit_price === 0.3, JSON.stringify([first?.unit_price, second?.unit_price]));
  check("booleans read", first?.is_active === true && second?.is_active === false);
  check("history names the workbook", await b.waitFor(`[...document.querySelectorAll('[data-testid=import-row]')].some(r => r.innerText.includes('products-${T}.xlsx'))`, 10000));

  await b.fill("select[aria-label='Records to import']", "customers");
  await upload(b, badBook);
  await clickButton(b, "Validate");
  check("row error shown for the workbook", await b.waitFor("document.querySelector('[data-testid=import-rejected]')?.innerText === '1'", 15000));
  const errors = await b.eval("[...document.querySelectorAll('[data-testid=import-error]')].map(r => r.innerText)");
  check("error cites spreadsheet row 3", errors.length >= 1 && errors.every((e) => e.startsWith("3")), JSON.stringify(errors));
  check("nothing written by validation", !(await api("GET", `/customers?search=E2E-XC1-${T}`)).body.data.length);

  const forged = await apiAs("sales", "POST", "/imports/products", { file_name: "x.xlsx", file_type: "xlsx", content: "UEsFBgAAAAAAAAAAAAAAAAAAAAAAAA==" });
  check("sales cannot import workbooks (403)", forged.status === 403);
  const notBase64 = await api("POST", "/imports/products", { file_name: "x.xlsx", file_type: "xlsx", content: "not base64!" });
  check("invalid base64 refused (422)", notBase64.status === 422);

  console.log("== Customer clusters ==");
  const errorsBefore = b.consoleErrors.length;
  const report = (await api("GET", "/analytics/clusters")).body.data;
  check("API clusters customers", report.k >= 2 && report.clusters.length === report.k, JSON.stringify({ k: report.k, customers: report.customers }));
  await b.goto("/analytics/segments");
  check("clusters panel ready", await ready(b));
  const shown = await tableRows(b, "clusters-table");
  check("one row per cluster", shown.length === report.k, `${shown.length} vs ${report.k}`);
  check(
    "cluster sizes and profiles match the API",
    report.clusters.every((c, i) => shown[i]?.[0].includes(`Cluster ${c.cluster}`) && shown[i][0].includes(c.profile) && shown[i][1].startsWith(c.customers.toLocaleString("en-US"))),
    JSON.stringify(shown.slice(0, 2)),
  );
  check("silhouette explained", (await text(b, "clusters-quality")).includes(`Silhouette score ${report.silhouette.toFixed(2)}`));
  check("automatic k described", (await b.text()).includes(`in ${report.k} clusters`) && (await b.text()).includes("number chosen automatically"));

  await b.eval("[...document.querySelectorAll('[data-testid=clusters-table] button')][0].click()");
  const one = (await api("GET", "/analytics/clusters/customers?cluster=1&limit=25&offset=0")).body.data;
  check("members filtered to cluster 1", await b.waitFor("document.body.innerText.includes('Customers in cluster 1')", 10000));
  check(
    "member list matches the API",
    await b.waitFor(
      `(() => { const rows = [...document.querySelectorAll('[data-testid=cluster-members-table] tbody tr')]; return rows.length === ${one.items.length} && rows.every(r => r.children[1].innerText.trim() === '1') && rows[0].innerText.includes(${JSON.stringify(one.items[0].customer_code)}); })()`,
      15000,
    ),
  );

  const fixedK = Math.min(3, report.customers);
  await b.fill("select[aria-label='Number of clusters']", String(fixedK));
  check("chosen k applied", await b.waitFor(`document.querySelector('[data-testid=clusters-panel]')?.dataset.state === 'ready' && document.querySelectorAll('[data-testid=clusters-table] tbody tr').length === ${fixedK}`, 30000));
  check("cluster choice reset with a new k", (await b.text()).includes("All clustered customers") && (await b.text()).includes("number chosen by you"));

  await b.fill("input[type=date]", "2000-01-01");
  check("a day before any order shows the empty state", await b.waitFor("document.body.innerText.includes('Not enough customers to cluster')", 30000));
  check("no browser console errors on the segments page", b.consoleErrors.length === errorsBefore, b.consoleErrors.slice(errorsBefore, errorsBefore + 3).join(" | "));
} finally {
  await b.close();
}

console.log("== Clusters for other roles ==");
for (const role of ["sales", "analyst"]) {
  const rb = await launch();
  try {
    check(`${role} signs in`, await rb.login(role));
    await rb.goto("/analytics/segments");
    check(`${role} sees the clusters`, await ready(rb));
  } finally {
    await rb.close();
  }
}
const noRole = await apiAs("norole", "GET", "/analytics/clusters");
check("a user without a role is refused (403)", noRole.status === 403);

for (const p of (await api("GET", `/products?search=${T}`)).body.data) await api("DELETE", `/products/${p.id}`);
rmSync(dir, { recursive: true, force: true });
process.exit(summary() ? 0 : 1);
