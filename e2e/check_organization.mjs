// Departments, employees, sales targets and the order salesperson, through the
// browser UI (isolated E2E database only).
import { check, launch, summary } from "./cdp.mjs";
import { api, apiAs, tag } from "./api.mjs";

const T = tag();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const dialogText = () => b.eval("document.querySelector('[role=dialog]')?.innerText ?? ''");
const submitDialog = () => b.click("[role=dialog] button[type=submit]");
const waitText = (text, ms = 15000) => b.waitFor(`document.body.innerText.includes(${JSON.stringify(text)})`, ms);
const openNew = async (label, firstField) => {
  for (let i = 0; i < 20; i++) {
    await b.waitFor(`[...document.querySelectorAll('button')].some(e => e.innerText.trim() === ${JSON.stringify(label)} && !e.disabled)`, 10000);
    await b.clickText(label);
    if (await b.waitFor(`document.querySelector('#${firstField}')`, 1500)) return true;
  }
  return false;
};
const thisMonth = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`; };

const DEPT = `E2E Sales ${T}`;
const CODE = `E2E-EMP-${T}`;
const customer = (await api("POST", "/customers", { customer_code: `E2E-OC-${T}`, customer_type: "BUSINESS", company_name: `Org Buyer ${T}` })).body.data;
const product = (await api("POST", "/products", { product_code: `E2E-OP-${T}`, name: `Org Item ${T}`, unit_price: "50.00", cost_price: "20.00", quantity_on_hand: 50 })).body.data;
const cleanup = { orders: [], targets: [], employees: [], departments: [] };

const b = await launch();
try {
  check("fixtures created", Boolean(customer?.id && product?.id));
  check("admin signs in", await b.login("admin"));

  console.log("== Departments ==");
  await b.goto("/departments");
  check("departments page loads", await b.waitFor("document.querySelector('table') || document.body.innerText.includes('No departments yet')", 20000));
  check("new department form opens", await openNew("New department", "department-name"));
  await submitDialog();
  await sleep(300);
  check("department name required", (await dialogText()).includes("Name is required."));
  await b.fill("#department-name", DEPT);
  await b.fill("#department-description", "Field sales team");
  await submitDialog();
  check("department created", await waitText(`Department ${DEPT} created.`));
  const dept = (await api("GET", "/departments")).body.data.find((d) => d.name === DEPT);
  if (dept) cleanup.departments.push(dept.id);
  check("department stored", Boolean(dept) && dept.description === "Field sales team");
  await openNew("New department", "department-name");
  await b.fill("#department-name", DEPT.toUpperCase());
  await submitDialog();
  check("duplicate name (any case) reported on the field", await b.waitFor("document.querySelector('#department-name-msg')?.innerText === 'Department name already exists'", 10000));
  await b.click("[role=dialog] button[aria-label=Close]");

  console.log("== Employees ==");
  await b.goto("/employees");
  check("employees page loads", await b.waitFor("document.querySelector('table') || document.body.innerText.includes('No employees yet')", 20000));
  check("new employee form opens", await openNew("New employee", "employee-employee_code"));
  await b.fill("#employee-hire_date", "2999-01-01");
  await b.fill("#employee-email", "not-an-email");
  await submitDialog();
  await sleep(300);
  const t1 = await dialogText();
  check("required fields reported", t1.includes("Employee code is required.") && t1.includes("Select a department from the list.") && t1.includes("First name is required."));
  check("invalid email and future hire date rejected", t1.includes("Enter a valid email address.") && t1.includes("Hire date cannot be in the future."));
  await b.fill("#employee-employee_code", CODE);
  await b.fill("#employee-department_id", dept.id);
  await b.fill("#employee-first_name", "Dana");
  await b.fill("#employee-last_name", `Seller${T}`);
  await b.fill("#employee-email", `dana.${T.toLowerCase()}@example.com`);
  await b.fill("#employee-job_title", "Account Executive");
  await b.fill("#employee-hire_date", "2024-02-01");
  await submitDialog();
  check("employee created", await waitText(`Employee Dana Seller${T} created.`));
  const emp = (await api("GET", "/employees")).body.data.find((e) => e.employee_code === CODE);
  if (emp) cleanup.employees.push(emp.id);
  check("employee stored with department", emp?.department_id === dept.id && emp.job_title === "Account Executive");
  check("row shows name, code and department", await b.waitFor(`[...document.querySelectorAll('tbody tr')].some(r => r.innerText.includes('Dana Seller${T}') && r.innerText.includes(${JSON.stringify(CODE)}) && r.innerText.includes(${JSON.stringify(DEPT)}))`, 10000));
  await openNew("New employee", "employee-employee_code");
  await b.fill("#employee-employee_code", CODE);
  await b.fill("#employee-department_id", dept.id);
  await b.fill("#employee-first_name", "Sam");
  await b.fill("#employee-last_name", "Dup");
  await b.fill("#employee-email", `sam.${T.toLowerCase()}@example.com`);
  await submitDialog();
  check("duplicate employee code reported on the field", await b.waitFor("document.querySelector('#employee-employee_code-msg')?.innerText === 'Employee code already exists'", 10000));
  await b.click("[role=dialog] button[aria-label=Close]");
  await b.fill("select[aria-label='Filter by department']", dept.id);
  check("department filter", await b.waitFor("document.querySelectorAll('tbody tr').length === 1", 5000));
  await b.fill("select[aria-label='Filter by department']", "");

  console.log("== Salesperson on orders ==");
  await b.goto("/orders");
  check("order form opens", await openNew("New order", "order-customer"));
  check("salesperson picker lists the employee", await b.waitFor(`[...document.querySelectorAll('#order-salesperson option')].some(o => o.value === ${JSON.stringify(emp.id)})`, 5000));
  await b.fill("#order-customer", customer.id);
  await b.fill("#item-1-product", product.id);
  await b.waitFor("document.querySelector('#item-1-price')?.value === '50.00'", 5000);
  await b.fill("#item-1-quantity", "2");
  await b.fill("#order-shipping", "9 Target Road, Springfield");
  await b.fill("#order-salesperson", emp.id);
  await submitDialog();
  check("order created", await waitText("created. Total $100.00."));
  const order = (await api("GET", "/orders")).body.data.find((o) => o.customer_id === customer.id);
  if (order) cleanup.orders.push(order.id);
  check("order stored with salesperson", order?.salesperson_id === emp.id);
  await b.goto(`/orders?view=${order.id}`);
  check("details show the salesperson", await b.waitFor(`document.querySelector('[role=dialog]')?.innerText.includes('Dana Seller${T} (${CODE})')`, 20000));
  await b.goto("/orders");
  await b.waitFor(`document.querySelector("button[aria-label='Edit ${order.order_number}']")`, 20000);
  await sleep(800);
  await b.click(`button[aria-label='Edit ${order.order_number}']`);
  check("edit form keeps the salesperson", await b.waitFor(`document.querySelector('#order-salesperson')?.value === ${JSON.stringify(emp.id)}`, 10000));
  await b.click("[role=dialog] button[aria-label=Close]");

  console.log("== Sales targets ==");
  await b.goto("/targets");
  check("targets page loads", await b.waitFor("document.querySelector('table') || document.body.innerText.includes('No sales targets yet')", 20000));
  check("new target form opens", await openNew("New target", "target-owner"));
  check("month defaults to the current month", (await b.eval("document.querySelector('#target-month').value")) === thisMonth());
  await b.fill("#target-amount", "-5");
  await submitDialog();
  await sleep(300);
  check("owner and positive amount required", (await dialogText()).includes("Select an employee from the list.") && (await dialogText()).includes("Enter a positive amount with at most 2 decimals."));
  await b.fill("#target-owner", emp.id);
  await b.fill("#target-amount", "400");
  await submitDialog();
  check("target created", await waitText(`Target of $400.00 set for Dana Seller${T}`));
  let targets = (await api("GET", `/sales-targets?employee_id=${emp.id}`)).body.data;
  targets.forEach((x) => cleanup.targets.push(x.id));
  check("API reports progress from the order", targets[0]?.achieved_amount === 100 && targets[0].progress_percent === 25);
  const label = `Dana Seller${T} ${thisMonth()}`;
  const row = `[...document.querySelectorAll('[data-testid=target-row]')].find(r => r.innerText.includes('Dana Seller${T}'))`;
  check("row shows target, achieved and progress", await b.waitFor(`${row}?.innerText.includes('$400.00') && ${row}?.innerText.includes('$100.00') && ${row}?.innerText.includes('25.0%')`, 10000));
  check("progress bar value", (await b.eval(`document.querySelector("[aria-label='Progress ${label}']")?.getAttribute('aria-valuenow')`)) === "25");
  await openNew("New target", "target-owner");
  await b.fill("#target-owner", emp.id);
  await b.fill("#target-amount", "100");
  await submitDialog();
  check("second target in the same month refused on the field", await b.waitFor("document.querySelector('#target-month-msg')?.innerText === 'A target already exists for this owner and month'", 10000));
  await b.click("#target-owner-department");
  await b.fill("#target-owner", dept.id);
  await submitDialog();
  check("department target created", await waitText(`Target of $100.00 set for ${DEPT}`));
  targets = (await api("GET", `/sales-targets?department_id=${dept.id}`)).body.data;
  targets.forEach((x) => cleanup.targets.push(x.id));
  check("department target counts its employee's order", targets[0]?.achieved_amount === 100 && targets[0].progress_percent === 100);
  await b.click(`button[aria-label='Edit ${label}']`);
  await b.waitFor("document.querySelector('#target-amount')?.value === '400.00'", 5000);
  await b.fill("#target-amount", "200");
  await submitDialog();
  check("target updated", await waitText(`Target for Dana Seller${T} in`));
  check("progress recalculated", await b.waitFor(`${row}?.innerText.includes('50.0%')`, 10000));
  await b.fill("input[aria-label='Filter by month']", "2001-01");
  check("month filter", await waitText("No matching targets", 5000));
  await b.fill("input[aria-label='Filter by month']", "");

  console.log("== Deactivated and protected employees ==");
  await b.goto("/employees");
  await b.waitFor(`document.querySelector("button[aria-label='Delete ${CODE}']")`, 20000);
  await b.click(`button[aria-label='Delete ${CODE}']`);
  await b.waitFor("document.querySelector('[role=dialog]')", 5000);
  await b.clickText("Delete employee", "document.querySelector('[role=dialog]')");
  check("employee with orders cannot be deleted", await b.waitFor("document.querySelector('[role=dialog]')?.innerText.includes('Employee has orders or sales targets and cannot be deleted')", 10000));
  await b.clickText("Cancel", "document.querySelector('[role=dialog]')");
  await b.waitFor("!document.querySelector('[role=dialog]')", 5000);
  await b.click(`button[aria-label='Edit ${CODE}']`);
  await b.waitFor("document.querySelector('#employee-is_active')", 10000);
  await b.click("#employee-is_active");
  await submitDialog();
  check("employee deactivated", await waitText(`Employee Dana Seller${T} updated.`));
  await b.goto("/orders");
  await openNew("New order", "order-customer");
  check("inactive employee not offered for new orders", !(await b.eval(`[...document.querySelectorAll('#order-salesperson option')].some(o => o.value === ${JSON.stringify(emp.id)})`)));

  check("no browser console errors", b.consoleErrors.length === 0, b.consoleErrors.slice(0, 3).join(" | "));
} finally {
  await b.close();
}

console.log("== Role-based controls ==");
const firstTarget = cleanup.targets[0];
for (const [role, canWrite] of [["manager", true], ["sales", false], ["analyst", false]]) {
  const rb = await launch();
  try {
    check(`${role} signs in`, await rb.login(role));
    await rb.goto("/employees");
    check(`${role}: employees visible`, await rb.waitFor(`document.body.innerText.includes(${JSON.stringify(CODE)})`, 20000));
    await sleep(500);
    const hasNew = (label) => rb.eval(`[...document.querySelectorAll('button')].some(e => e.innerText.trim() === ${JSON.stringify(label)})`);
    check(`${role}: New employee ${canWrite ? "shown" : "hidden"}`, (await hasNew("New employee")) === canWrite);
    check(`${role}: employee edit ${canWrite ? "shown" : "hidden"}`, (await rb.eval(`Boolean(document.querySelector("button[aria-label='Edit ${CODE}']"))`)) === canWrite);
    check(`${role}: employee delete hidden`, !(await rb.eval(`Boolean(document.querySelector("button[aria-label='Delete ${CODE}']"))`)));
    await rb.goto("/targets");
    check(`${role}: targets visible`, await rb.waitFor(`document.body.innerText.includes('Dana Seller${T}')`, 20000));
    await sleep(500);
    check(`${role}: New target ${canWrite ? "shown" : "hidden"}`, (await hasNew("New target")) === canWrite);
    check(`${role}: no browser console errors`, rb.consoleErrors.length === 0, rb.consoleErrors.slice(0, 3).join(" | "));
  } finally {
    await rb.close();
  }
  if (!canWrite) {
    const forged = await apiAs(role, "POST", "/departments", { name: `Forged ${role} ${T}` });
    check(`${role}: backend refuses department create (403)`, forged.status === 403);
    check(`${role}: backend refuses target update (403)`, (await apiAs(role, "PUT", `/sales-targets/${firstTarget}`, { department_id: dept_id(), target_period: "2001-01-01", target_amount: "1.00" })).status === 403);
  }
}
function dept_id() { return cleanup.departments[0]; }

for (const id of cleanup.orders) await api("DELETE", `/orders/${id}`);
for (const id of cleanup.targets) await api("DELETE", `/sales-targets/${id}`);
for (const id of cleanup.employees) await api("DELETE", `/employees/${id}`);
for (const id of cleanup.departments) await api("DELETE", `/departments/${id}`);
await api("DELETE", `/products/${product.id}`);
await api("DELETE", `/customers/${customer.id}`);
process.exit(summary() ? 0 : 1);
