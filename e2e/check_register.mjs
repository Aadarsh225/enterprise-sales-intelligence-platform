// Create account (self-registration), through the browser UI (isolated E2E
// database only). Each run registers one new, role-less test account.
import { BASE, check, launch, summary } from "./cdp.mjs";
import { api, tag } from "./api.mjs";

const T = tag().toLowerCase();
const EMAIL = `e2e.register.${T}@example.com`;
const PASSWORD = `Reg-${T}-Passw0rd!`;

const b = await launch();
try {
  console.log("== Page ==");
  await b.goto("/login");
  check("login page links to create account", await b.waitFor("!!document.querySelector('a[href=\"/register\"]')", 20000));
  await b.goto("/register");
  check("register page opens when signed out", await b.waitFor("location.pathname === '/register' && !!document.querySelector('#register-email')", 20000));
  await b.hydrated("button[type=submit]");

  console.log("== Validation ==");
  await b.click("button[type=submit]");
  check("empty form shows required fields", await b.waitFor("document.body.innerText.includes('First name is required.') && document.body.innerText.includes('Email is required.')", 5000));
  await b.fill("#register-first_name", "E2E");
  await b.fill("#register-last_name", "Register");
  await b.fill("#register-email", EMAIL);
  await b.fill("#register-password", PASSWORD);
  await b.fill("#register-confirm", `${PASSWORD}x`);
  await b.click("button[type=submit]");
  check("mismatched passwords caught", await b.waitFor("document.body.innerText.includes('The passwords do not match.')", 5000));

  console.log("== Create ==");
  await b.fill("#register-confirm", PASSWORD);
  await b.click("button[type=submit]");
  check("account created message", await b.waitFor(`document.querySelector('[data-testid=register-success]')?.innerText.includes(${JSON.stringify(`Account created for ${EMAIL}.`)})`, 15000));
  check("explains that a role is needed", (await b.text()).includes("An administrator must give your account a role"));
  check("password fields cleared", !(await b.eval("!!document.querySelector('#register-password')")));

  const users = await fetch(`${BASE}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Origin: BASE },
    body: JSON.stringify({ email: EMAIL, password: PASSWORD }),
  });
  check("new account can sign in through the web app", users.status === 200);
  const audit = (await api("GET", "/audit-logs?resource_type=users&action=CREATE&limit=10")).body.data.items;
  check("registration recorded in the audit log", audit.some((e) => e.new_values?.email === EMAIL));
  check("password never stored in the audit log", !JSON.stringify(audit).includes(PASSWORD));

  console.log("== Duplicate ==");
  await b.goto("/register");
  await b.hydrated("button[type=submit]");
  await b.fill("#register-first_name", "E2E");
  await b.fill("#register-last_name", "Again");
  await b.fill("#register-email", EMAIL);
  await b.fill("#register-password", PASSWORD);
  await b.fill("#register-confirm", PASSWORD);
  await b.click("button[type=submit]");
  check("duplicate email shown on the field", await b.waitFor("document.body.innerText.includes('An account with this email already exists')", 10000));
  check("no second account created", !(await b.eval("!!document.querySelector('[data-testid=register-success]')")));

  console.log("== Sign in without a role ==");
  await b.goto("/login");
  await b.hydrated("button[type=submit]");
  await b.fill("#email", EMAIL);
  await b.fill("#password", PASSWORD);
  await b.click("button[type=submit]");
  check("signs in to the app", await b.waitFor("location.pathname === '/'", 30000));
  check("no-role notice shown", await b.waitFor("document.body.innerText.includes('Your account has no role assigned')", 20000));
  await b.goto("/customers");
  check("business data refused", await b.waitFor("document.body.innerText.includes('Access restricted')", 20000));
  await b.goto("/register");
  check("signed-in user is sent away from register", await b.waitFor("location.pathname === '/'", 15000));
  check("no browser console errors", b.consoleErrors.filter((e) => !/403/.test(e)).length === 0, b.consoleErrors.slice(0, 3).join(" | "));
} finally {
  await b.close();
}

console.log("== Gateway rules ==");
const crossSite = await fetch(`${BASE}/api/auth/register`, {
  method: "POST",
  headers: { "Content-Type": "application/json", Origin: "https://evil.example" },
  body: JSON.stringify({ first_name: "Evil", last_name: "Site", email: `evil.${T}@example.com`, password: PASSWORD }),
});
check("cross-site registration rejected (403)", crossSite.status === 403);
const missing = await fetch(`${BASE}/api/auth/register`, {
  method: "POST",
  headers: { "Content-Type": "application/json", Origin: BASE },
  body: JSON.stringify({ email: `missing.${T}@example.com`, password: PASSWORD }),
});
check("missing fields rejected (422)", missing.status === 422);
const shortPassword = await fetch(`${BASE}/api/auth/register`, {
  method: "POST",
  headers: { "Content-Type": "application/json", Origin: BASE },
  body: JSON.stringify({ first_name: "Short", last_name: "Password", email: `short.${T}@example.com`, password: "short" }),
});
check("API password rules still enforced (422)", shortPassword.status === 422);

process.exit(summary() ? 0 : 1);
