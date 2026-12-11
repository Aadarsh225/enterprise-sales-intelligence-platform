// Audit log: changes and sign-ins are recorded and shown to administrators
// only, through the browser UI (isolated E2E database only).
import { check, launch, summary, USERS } from "./cdp.mjs";
import { API, api, apiAs, tag } from "./api.mjs";

const T = tag();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const NAME = `E2E Audit ${T}`;
const RENAMED = `E2E Audited ${T}`;

// Arrange: create, rename and delete a category, and fail one sign-in.
const created = await api("POST", "/categories", { name: NAME });
const category = created.body?.data;
const renamed = await api("PUT", `/categories/${category?.id}`, { name: RENAMED });
const deleted = await api("DELETE", `/categories/${category?.id}`);
const badLogin = await fetch(`${API}/auth/login`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ email: USERS.analyst.email, password: `Wrong-${T}-Passw0rd!` }),
});

check("fixtures: category created, renamed and deleted", created.status === 201 && renamed.status === 200 && deleted.status === 200);
check("fixtures: wrong password rejected", badLogin.status === 401);

console.log("== API ==");
const byResource = await api("GET", `/audit-logs?resource_id=${category.id}`);
const actions = byResource.body.data.items.map((e) => e.action);
check("category history recorded newest first", JSON.stringify(actions) === JSON.stringify(["DELETE", "UPDATE", "CREATE"]), JSON.stringify(actions));
const update = byResource.body.data.items.find((e) => e.action === "UPDATE");
check("update stores only the changed field", JSON.stringify(update?.old_values) === JSON.stringify({ name: NAME }) && JSON.stringify(update?.new_values) === JSON.stringify({ name: RENAMED }));
check("entries name the admin", byResource.body.data.items.every((e) => e.user_email === USERS.admin.email));
const failed = (await api("GET", "/audit-logs?action=LOGIN_FAILED&limit=5")).body.data.items[0];
check("failed sign-in recorded with reason", failed?.new_values?.email === USERS.analyst.email && failed?.new_values?.reason === "wrong password");
check("password never stored", !JSON.stringify(failed ?? {}).includes(`Wrong-${T}`));
for (const role of ["manager", "sales", "analyst"]) {
  check(`${role}: API refuses the audit log (403)`, (await apiAs(role, "GET", "/audit-logs")).status === 403);
}
check("invalid action filter rejected (422)", (await api("GET", "/audit-logs?action=EXPLODE")).status === 422);

const b = await launch();
try {
  console.log("== Admin UI ==");
  check("admin signs in", await b.login("admin"));
  const links = await b.eval("[...document.querySelectorAll('nav[aria-label=\"Main navigation\"] a')].map(a => a.getAttribute('href'))");
  check("admin sidebar shows Audit log", links.includes("/audit"), JSON.stringify(links));

  await b.goto("/audit");
  check("audit page loads", await b.waitFor("document.querySelectorAll('[data-testid=audit-row]').length > 0", 20000));
  check("range shown", await b.waitFor("/^Showing 1–\\d+ of \\d+$/.test(document.querySelector('[data-testid=audit-range]')?.innerText ?? '')", 10000));
  check("own sign-in listed", await b.waitFor(`[...document.querySelectorAll('[data-testid=audit-row]')].some(r => r.innerText.includes('Signed in') && r.innerText.includes(${JSON.stringify(USERS.admin.email)}))`, 10000));

  await b.fill("select[aria-label='Filter by resource']", "categories");
  await b.fill("select[aria-label='Filter by action']", "UPDATE");
  check(
    "filters narrow to category updates",
    await b.waitFor("(() => { const rows = [...document.querySelectorAll('[data-testid=audit-row]')]; return rows.length > 0 && rows.every(r => r.innerText.includes('Updated') && r.innerText.includes('Categories')); })()", 15000),
  );
  await b.eval(`(() => { const row = [...document.querySelectorAll('[data-testid=audit-row]')].find(r => r.innerText.includes(${JSON.stringify(category.id.slice(0, 8))})); row?.querySelector('button')?.click(); return Boolean(row); })()`);
  check(
    "details show the name before and after",
    await b.waitFor(`[...document.querySelectorAll('[data-testid=audit-change]')].some(r => r.innerText.includes(${JSON.stringify(NAME)}) && r.innerText.includes(${JSON.stringify(RENAMED)}))`, 10000),
  );

  await b.fill("select[aria-label='Filter by resource']", "");
  await b.fill("select[aria-label='Filter by action']", "LOGIN_FAILED");
  check(
    "failed sign-in shown",
    await b.waitFor(`[...document.querySelectorAll('[data-testid=audit-row]')].some(r => r.innerText.includes('Sign-in failed') && r.innerText.includes(${JSON.stringify(USERS.analyst.email)}))`, 15000),
  );
  check("admin: no browser console errors", b.consoleErrors.length === 0, b.consoleErrors.slice(0, 3).join(" | "));
} finally {
  await b.close();
}

console.log("== Other roles ==");
for (const role of ["manager", "analyst"]) {
  const rb = await launch();
  try {
    check(`${role} signs in`, await rb.login(role));
    await sleep(300);
    const links = await rb.eval("[...document.querySelectorAll('nav[aria-label=\"Main navigation\"] a')].map(a => a.getAttribute('href'))");
    check(`${role}: sidebar hides Audit log`, !links.includes("/audit") && links.includes("/settings"), JSON.stringify(links));
    await rb.goto("/audit");
    check(`${role}: page shows access restricted`, await rb.waitFor("document.body.innerText.includes('Access restricted')", 20000));
    check(`${role}: no audit rows rendered`, (await rb.eval("document.querySelectorAll('[data-testid=audit-row]').length")) === 0);
  } finally {
    await rb.close();
  }
}

process.exit(summary() ? 0 : 1);
