// Role-based UI E2E: every role sees only the controls the backend allows,
// and the backend still refuses forbidden requests. Isolated E2E database only.
import { check, launch, summary } from "./cdp.mjs";
import { api, apiAs, tag } from "./api.mjs";

const T = tag();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// Enforced matrix (mirrors require_role() in the backend and its tests).
const EXPECTED = {
  admin: { roles: ["ADMIN"], customer: "CRUD", product: "CRUD", order: "CRUD", employee: "CRUD", target: "CRUD" },
  manager: { roles: ["MANAGER"], customer: "CRU", product: "CRU", order: "CRU", employee: "CRU", target: "CRU" },
  sales: { roles: ["SALES"], customer: "CRU", product: "R", order: "CRU", employee: "R", target: "R" },
  analyst: { roles: ["ANALYST"], customer: "R", product: "R", order: "R", employee: "R", target: "R" },
  norole: { roles: [], customer: "", product: "", order: "", employee: "", target: "" },
};
const LETTER = { create: "C", read: "R", update: "U", delete: "D" };
const expectedPermissions = (role) =>
  ["customer", "employee", "order", "product", "target"]
    .flatMap((res) => ["create", "delete", "read", "update"].filter((a) => EXPECTED[role][res].includes(LETTER[a])).map((a) => `${res}:${a}`))
    .sort();

// Fixtures, one of each record so row actions can be inspected.
const customer = (await api("POST", "/customers", { customer_code: `E2E-RC-${T}`, customer_type: "BUSINESS", company_name: `RBAC Buyer ${T}` })).body.data;
const product = (await api("POST", "/products", { product_code: `E2E-RP-${T}`, name: `RBAC Item ${T}`, unit_price: "10.00", cost_price: "4.00", quantity_on_hand: 5 })).body.data;
const order = (await api("POST", "/orders", { customer_id: customer.id, items: [{ product_id: product.id, quantity: 1, unit_price: "10.00" }], shipping_address: "1 RBAC Road", billing_address: "1 RBAC Road" })).body.data;
check("fixtures created", Boolean(customer?.id && product?.id && order?.id));

const PAGES = [
  { res: "customer", path: "/customers", newLabel: "New customer", code: customer.customer_code, api: "/customers", body: { customer_code: `E2E-X-${T}`, customer_type: "BUSINESS", company_name: "Should Not Exist" } },
  { res: "product", path: "/products", newLabel: "New product", code: product.product_code, api: "/products", body: { product_code: `E2E-X-${T}`, name: "Should Not Exist", unit_price: "1.00", cost_price: "1.00", quantity_on_hand: 0 } },
  { res: "order", path: "/orders", newLabel: "New order", code: order.order_number, api: "/orders", body: { customer_id: customer.id, items: [{ product_id: product.id, quantity: 1, unit_price: "1.00" }], shipping_address: "No Such Place", billing_address: "No Such Place" } },
];

try {
  for (const role of Object.keys(EXPECTED)) {
    console.log(`== ${role} ==`);
    const exp = EXPECTED[role];
    const b = await launch();
    try {
      check(`${role}: signs in`, await b.login(role));

      // /auth/me through the BFF gateway carries the backend's roles and permissions.
      const me = await b.eval("fetch('/api/backend/auth/me').then(r => r.json())");
      check(`${role}: /auth/me roles`, JSON.stringify(me.data.roles) === JSON.stringify(exp.roles), JSON.stringify(me.data.roles));
      check(`${role}: /auth/me permissions match enforcement`, JSON.stringify(me.data.permissions) === JSON.stringify(expectedPermissions(role)), JSON.stringify(me.data.permissions));
      check(`${role}: no-role notice shown only without roles`, (await b.text()).includes("Your account has no role assigned") === (exp.roles.length === 0));

      for (const page of PAGES) {
        const allowed = exp[page.res];
        await b.goto(page.path);
        if (!allowed.includes("R")) {
          check(`${role} ${page.path}: 403 shown as access restricted`, await b.waitFor("document.body.innerText.includes('Access restricted')", 20000));
          check(`${role} ${page.path}: no create button`, !(await b.eval(`[...document.querySelectorAll('button')].some(e => e.innerText.trim() === ${JSON.stringify(page.newLabel)})`)));
        } else {
          const rowReady = await b.waitFor(`!!document.querySelector("button[aria-label='View ${page.code}']")`, 20000);
          check(`${role} ${page.path}: list loads`, rowReady);
          await sleep(300);
          const has = (sel) => b.eval(`!!document.querySelector(${JSON.stringify(sel)})`);
          const newBtn = await b.eval(`[...document.querySelectorAll('button')].some(e => e.innerText.trim() === ${JSON.stringify(page.newLabel)})`);
          check(`${role} ${page.path}: create button ${allowed.includes("C") ? "shown" : "hidden"}`, newBtn === allowed.includes("C"));
          check(`${role} ${page.path}: edit ${allowed.includes("U") ? "shown" : "hidden"}`, (await has(`button[aria-label='Edit ${page.code}']`)) === allowed.includes("U"));
          check(`${role} ${page.path}: delete ${allowed.includes("D") ? "shown" : "hidden"}`, (await has(`button[aria-label='Delete ${page.code}']`)) === allowed.includes("D"));
        }

        // Hidden controls are only a convenience: a forged request is still refused by the backend.
        if (!allowed.includes("C")) {
          const forged = await b.eval(`fetch('/api/backend${page.api}', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: ${JSON.stringify(JSON.stringify(page.body))} }).then(r => r.status)`);
          check(`${role} ${page.path}: forged create refused (403)`, forged === 403, String(forged));
        }
        if (!allowed.includes("D")) {
          const id = page.res === "customer" ? customer.id : page.res === "product" ? product.id : order.id;
          check(`${role} ${page.path}: delete refused by API (403)`, (await apiAs(role, "DELETE", `${page.api}/${id}`)).status === 403);
        }
      }

      check(`${role}: session still valid after 403s (no forced logout)`, (await b.path()).startsWith("/orders"));
      check(`${role}: no browser console errors`, b.consoleErrors.length === 0, b.consoleErrors.slice(0, 3).join(" | "));
    } finally {
      await b.close();
    }
  }
  check("fixtures untouched by refused requests", (await api("GET", `/orders/${order.id}`)).status === 200 && (await api("GET", `/products/${product.id}`)).status === 200);
  check("no forged records stored", !(await api("GET", "/customers")).body.data.some((c) => c.customer_code === `E2E-X-${T}`) && !(await api("GET", "/products")).body.data.some((p) => p.product_code === `E2E-X-${T}`));
} finally {
  await api("DELETE", `/orders/${order.id}`);
  await api("DELETE", `/products/${product.id}`);
  await api("DELETE", `/customers/${customer.id}`);
}
process.exit(summary() ? 0 : 1);
