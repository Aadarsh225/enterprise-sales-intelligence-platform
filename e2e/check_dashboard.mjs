// Dashboard E2E: empty states, then real data after seeding through the API.
import { check, launch, summary, USERS } from "./cdp.mjs";

const API = process.env.E2E_API_URL ?? "http://127.0.0.1:8001/api/v1";
async function apiLogin(role) {
  const r = await fetch(`${API}/auth/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(USERS[role]) });
  return (await r.json()).data.access_token;
}
async function apiCall(token, method, path, body) {
  const r = await fetch(`${API}${path}`, {
    method, headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` }, body: body ? JSON.stringify(body) : undefined,
  });
  return { status: r.status, body: await r.json() };
}

const b = await launch();
try {
  console.log("== Browser login ==");
  check("admin signs in through the login form", await b.login("admin"));
  const flags = await b.cookieFlags();
  check("browser cookie is HttpOnly + SameSite=Strict", flags?.httpOnly && flags?.sameSite === "Strict", JSON.stringify(flags));
  check("page JavaScript cannot read the session cookie", !(await b.jsCanSeeCookie()));

  const token = await apiLogin("admin");
  const existing = (await apiCall(token, "GET", "/orders")).body.data;
  if (existing.length === 0) {
    console.log("== Empty dashboard ==");
    await b.waitFor("!document.body.innerText.includes('Loading')", 20000);
    const t = await b.text();
    check("empty orders state shown", t.includes("No orders yet"));
    check("empty chart state shown", t.includes("No order data yet"));
  }

  console.log("== Seed data through the API ==");
  const tag = Date.now().toString(36).toUpperCase();
  const c1 = (await apiCall(token, "POST", "/customers", { customer_code: `DASH-${tag}-1`, customer_type: "BUSINESS", company_name: "Dashboard Test Co" })).body.data;
  const c2 = (await apiCall(token, "POST", "/customers", { customer_code: `DASH-${tag}-2`, customer_type: "INDIVIDUAL", first_name: "Dana", last_name: "Tester" })).body.data;
  const p1 = (await apiCall(token, "POST", "/products", { product_code: `DASH-${tag}-P1`, name: "Dashboard Widget", unit_price: "12.50", cost_price: "5.00", quantity_on_hand: 10, is_active: true })).body.data;
  const p2 = (await apiCall(token, "POST", "/products", { product_code: `DASH-${tag}-P2`, name: "Dashboard Gadget", unit_price: "40.00", cost_price: "20.00", quantity_on_hand: 10, is_active: true })).body.data;
  const addr = "1 Dashboard Road";
  const o1 = await apiCall(token, "POST", "/orders", { customer_id: c1.id, items: [{ product_id: p1.id, quantity: 2, unit_price: "12.50" }, { product_id: p2.id, quantity: 1, unit_price: "40.00" }], shipping_address: addr, billing_address: addr });
  const o2 = await apiCall(token, "POST", "/orders", { customer_id: c2.id, items: [{ product_id: p2.id, quantity: 3, unit_price: "40.00" }], shipping_address: addr, billing_address: addr });
  check("seed orders created", o1.status === 201 && o2.status === 201, `${o1.status}/${o2.status}`);
  check("order responses include order_date", typeof o1.body.data.order_date === "string");

  const orders = (await apiCall(token, "GET", "/orders")).body.data;
  const customers = (await apiCall(token, "GET", "/customers")).body.data;
  const value = orders.filter((o) => o.status !== "CANCELLED").reduce((s, o) => s + o.total_amount, 0);
  const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(value);

  console.log("== Refresh shows the real data ==");
  // Refresh is disabled while the initial load is still running; wait for it.
  await b.waitFor("[...document.querySelectorAll('button')].some(e => e.innerText.trim() === 'Refresh' && !e.disabled)", 20000);
  check("refresh button clicked", await b.clickText("Refresh"));
  check("dashboard refreshes to the new order", await b.waitFor(`document.body.innerText.includes(${JSON.stringify(o2.body.data.order_number)})`, 20000));
  await b.waitFor("document.body.innerText.includes('Dashboard Widget +1 more')", 15000);
  const t = await b.text();
  check("Total Order Value matches API", t.includes(money), money);
  check("Total Orders matches API", new RegExp(`Total Orders\\s+${orders.length}\\b`).test(t), String(orders.length));
  check("Total Customers matches API", new RegExp(`Total Customers\\s+${customers.length}\\b`).test(t), String(customers.length));
  check("Growth Rate is marked unavailable (no fabricated figure)", /Growth Rate\s+Not available/.test(t));
  check("recent order shows customer name", t.includes("Dashboard Test Co") && t.includes("Dana Tester"));
  check("recent order shows product + count", t.includes("Dashboard Widget +1 more"));
  check("recent order shows amount", t.includes("$65.00") && t.includes("$120.00"));
  check("order status shown", t.includes("Pending"));
  check("chart renders an area", await b.waitFor("document.querySelector('.recharts-area-area, .recharts-area path')", 10000));
  check("no sample data remains", !t.includes("John Smith") && !t.includes("$128,450") && !t.includes("ORD-1001"));
  check("View All links to orders", await b.eval("[...document.querySelectorAll('a')].some(a => a.innerText.includes('View All') && a.getAttribute('href') === '/orders')"));

  console.log("== Navigation and logout ==");
  check("sidebar marks Dashboard active", await b.eval("document.querySelector('aside a[aria-current=page]')?.innerText.trim() === 'Dashboard'"));
  check("logout returns to login", await b.logout());
  await b.goto("/");
  check("dashboard requires login again", await b.waitFor("location.pathname === '/login'", 10000));

  check("no browser console errors", b.consoleErrors.length === 0, b.consoleErrors.slice(0, 3).join(" | "));
} finally {
  await b.close();
}
process.exit(summary() ? 0 : 1);
