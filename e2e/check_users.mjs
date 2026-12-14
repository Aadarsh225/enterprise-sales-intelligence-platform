// User administration, sign-out auditing and server-side order pricing
// (Day 29), through the browser UI and the API (isolated E2E database only).
// Each run registers one new test account and leaves it deactivated.
import { BASE, check, launch, summary, USERS } from "./cdp.mjs";
import { API, api, apiAs, tag } from "./api.mjs";

const T = tag().toLowerCase();
const EMAIL = `e2e.users.${T}@example.com`;
const PASSWORD = `Usr-${T}-Passw0rd!`;
const DIALOG = "document.querySelector('[role=dialog]')";

async function loginStatus(email, password) {
  const r = await fetch(`${API}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  return { status: r.status, token: r.status === 200 ? (await r.json()).data.access_token : null };
}

async function auditFor(action, userId) {
  const items = (await api("GET", `/audit-logs?resource_type=users&action=${action}&limit=50`)).body.data.items;
  return items.filter((e) => e.resource_id === userId);
}

const registered = await fetch(`${API}/auth/register`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ first_name: "E2E", last_name: `Users ${T}`, email: EMAIL, password: PASSWORD }),
});
check("test account registered", registered.status === 201);
const account = (await registered.json()).data;

const b = await launch();
try {
  console.log("== Page and access ==");
  check("admin signs in", await b.login("admin"));
  check("Users is in the admin navigation", await b.waitFor("!!document.querySelector('a[href=\"/users\"]')", 15000));
  await b.goto("/users");
  check("users list loads", await b.waitFor("document.querySelectorAll('[data-testid=user-row]').length > 0", 20000));
  check("admin's own row is marked", (await b.text()).includes("(you)"));
  check(
    "cannot deactivate yourself from the page",
    await b.eval(`[...document.querySelectorAll('[data-testid=user-row]')].some((r) => r.innerText.includes('(you)') && [...r.querySelectorAll('button')].some((x) => x.innerText.trim() === 'Deactivate' && x.disabled))`),
  );

  console.log("== Search and filters ==");
  await b.fill("input[type=search]", EMAIL);
  const onlyNew = `document.querySelectorAll('[data-testid=user-row]').length === 1 && document.querySelector('[data-testid=user-row]').innerText.includes(${JSON.stringify(EMAIL)})`;
  check("search finds the new account", await b.waitFor(onlyNew, 15000));
  check("new account has no role", (await b.eval("document.querySelector('[data-testid=user-row]').innerText")).includes("No role"));
  const noRole = (await api("GET", "/users?role=NONE&limit=100")).body.data.items;
  check("role filter NONE includes the new account", noRole.some((u) => u.email === EMAIL));

  console.log("== Assign a role ==");
  check("before: no business data", (await apiAs("norole", "GET", "/customers")).status === 403);
  await b.clickText("Edit roles");
  check("roles dialog opens", await b.waitFor(`${DIALOG}?.innerText.includes('Edit roles')`, 10000));
  await b.click("[data-testid=role-SALES]");
  await b.clickText("Save roles", DIALOG);
  check("toast confirms the change", await b.waitFor("document.body.innerText.includes('added SALES')", 15000));
  check("row shows the new role", await b.waitFor(`!document.querySelector('[role=dialog]') && document.querySelector('[data-testid=user-row]')?.innerText.includes('SALES')`, 15000));
  const signedIn = await loginStatus(EMAIL, PASSWORD);
  const customers = await fetch(`${API}/customers`, { headers: { Authorization: `Bearer ${signedIn.token}` } });
  check("the role takes effect", customers.status === 200);
  const assigned = await auditFor("ROLE_ASSIGNED", account.id);
  check("ROLE_ASSIGNED audited with the admin as actor", assigned.some((e) => e.new_values?.role === "SALES" && e.new_values?.via === "api" && e.user_email === USERS.admin.email));

  console.log("== Deactivate and reactivate ==");
  await b.clickText("Deactivate");
  check("confirmation explains the effect", await b.waitFor(`${DIALOG}?.innerText.includes('will no longer be able to sign in')`, 10000));
  await b.clickText("Deactivate", DIALOG);
  check("row shows inactive", await b.waitFor(`!document.querySelector('[role=dialog]') && document.querySelector('[data-testid=user-row]')?.innerText.includes('Inactive')`, 15000));
  check("deactivated account cannot sign in (403)", (await loginStatus(EMAIL, PASSWORD)).status === 403);
  const stale = await fetch(`${API}/customers`, { headers: { Authorization: `Bearer ${signedIn.token}` } });
  check("its open session stops working", stale.status === 401 || stale.status === 403);
  await b.clickText("Activate");
  await b.clickText("Activate", DIALOG);
  check("row shows active again", await b.waitFor(`!document.querySelector('[role=dialog]') && document.querySelector('[data-testid=user-row]')?.innerText.includes('Active') && !document.querySelector('[data-testid=user-row]').innerText.includes('Inactive')`, 15000));
  check("reactivated account signs in", (await loginStatus(EMAIL, PASSWORD)).status === 200);

  console.log("== Remove the role ==");
  await b.clickText("Edit roles");
  await b.waitFor(`${DIALOG}?.innerText.includes('Edit roles')`, 10000);
  await b.click("[data-testid=role-SALES]");
  await b.clickText("Save roles", DIALOG);
  check("row back to no role", await b.waitFor(`!document.querySelector('[role=dialog]') && document.querySelector('[data-testid=user-row]')?.innerText.includes('No role')`, 15000));
  check("ROLE_REVOKED audited", (await auditFor("ROLE_REVOKED", account.id)).some((e) => e.new_values?.role === "SALES"));

  console.log("== Audit page labels ==");
  await b.goto("/audit");
  await b.hydrated("select[aria-label='Filter by action']");
  check(
    "audit filter offers the new actions",
    await b.waitFor("['Signed out', 'Role assigned', 'Role removed'].every((t) => [...document.querySelectorAll('select[aria-label=\"Filter by action\"] option')].some((o) => o.textContent === t))", 10000),
  );

  console.log("== Sign-out is audited ==");
  const me = (await api("GET", "/auth/me")).body.data.sub;
  const before = (await auditFor("LOGOUT", me)).length;
  check("admin signs out", await b.logout());
  check("LOGOUT recorded for the admin", (await auditFor("LOGOUT", me)).length === before + 1);
  check("no browser console errors", b.consoleErrors.length === 0, b.consoleErrors.slice(0, 3).join(" | "));

  console.log("== Non-admins ==");
  check("sales signs in", await b.login("sales"));
  check("Users is hidden from sales", !(await b.eval("!!document.querySelector('a[href=\"/users\"]')")));
  const viaGateway = await b.eval("fetch('/api/backend/users').then(r => r.status)");
  check("sales refused through the gateway (403)", viaGateway === 403);
  for (const role of ["manager", "sales", "analyst", "norole"]) {
    check(`${role} refused by the API (403)`, (await apiAs(role, "PUT", `/users/${account.id}/roles`, { roles: ["ADMIN"] })).status === 403);
  }
} finally {
  await b.close();
}

console.log("== Server-side pricing ==");
const customer = (await api("POST", "/customers", { customer_code: `E2E-PR-${T}`, customer_type: "BUSINESS", company_name: `Pricing ${T}` })).body.data;
const product = (await api("POST", "/products", { product_code: `E2E-PR-${T}`, name: `Priced ${T}`, unit_price: "40.00", cost_price: "10.00", quantity_on_hand: 20 })).body.data;
const order = (price) => ({ customer_id: customer.id, items: [{ product_id: product.id, quantity: 1, unit_price: price }], shipping_address: "1 Price Road", billing_address: "1 Price Road" });
const cheap = await apiAs("sales", "POST", "/orders", order("1.00"));
check("sales cannot set a price below the catalogue (422)", cheap.status === 422 && String(cheap.body.detail).includes("catalogue price 40.00"));
const fair = await apiAs("sales", "POST", "/orders", order("40.00"));
check("sales can order at the catalogue price", fair.status === 201);
const deal = await apiAs("manager", "POST", "/orders", order("35.00"));
check("manager can agree a different price", deal.status === 201 && deal.body.data.total_amount === 35);
for (const created of [fair, deal]) {
  if (created.status === 201) await api("DELETE", `/orders/${created.body.data.id}`);
}
await api("DELETE", `/products/${product.id}`);
await api("DELETE", `/customers/${customer.id}`);

// Leave the test account switched off.
await api("PUT", `/users/${account.id}/status`, { is_active: false });
check("frontend still served", (await fetch(`${BASE}/login`)).status === 200);

process.exit(summary() ? 0 : 1);
