// Smoke test of a running `docker compose` stack (see docs/docker.md).
//
//   node e2e/check_docker.mjs
//
// Registers a throwaway user, grants it ADMIN with the CLI inside the backend
// container, signs in through the web app and exercises the main APIs. It
// writes a customer and a user, so point it at a test stack, never at real
// data. Not part of run_all.ps1, which targets the non-Docker E2E servers.
//
// Environment (defaults match docker-compose.yml):
//   DOCKER_WEB_URL        http://127.0.0.1:3000
//   DOCKER_API_URL        http://127.0.0.1:8000/api/v1
//   COMPOSE_PROJECT_NAME  nexasales
//   COMPOSE_ENV_FILE      .env (relative to the repository root)
import { execFileSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const WEB = process.env.DOCKER_WEB_URL ?? "http://127.0.0.1:3000";
const API = process.env.DOCKER_API_URL ?? "http://127.0.0.1:8000/api/v1";
const compose = [
  "compose",
  "--env-file", resolve(ROOT, process.env.COMPOSE_ENV_FILE ?? ".env"),
  "-p", process.env.COMPOSE_PROJECT_NAME ?? "nexasales",
];
const inContainer = (...args) => execFileSync("docker", [...compose, "exec", "-T", ...args], { cwd: ROOT, encoding: "utf8" }).trim();

const email = `docker-smoke.${Date.now()}@example.com`;
const password = randomBytes(12).toString("base64url");
let passed = 0, failed = 0;
const check = (name, ok, info = "") => {
  console.log(`[${ok ? "PASS" : "FAIL"}] ${name}${ok || !info ? "" : ` (${info})`}`);
  ok ? passed++ : failed++;
};

const health = await fetch(`${API}/health/database`);
check("API reaches the database", health.status === 200, String(health.status));
check("migrations applied (12 bi views)", inContainer("db", "sh", "-c", `psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "select count(*) from information_schema.views where table_schema = 'bi'"`) === "12");

const register = await fetch(`${API}/auth/register`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ first_name: "Docker", last_name: "Smoke", email, password }),
});
check("register", register.status === 201, String(register.status));
inContainer("backend", "python", "-m", "app.cli", "assign-role", "--email", email, "--role", "ADMIN");
check("ADMIN granted with the CLI in the container", true);

const page = await fetch(`${WEB}/login`);
check("login page served", page.status === 200 && (await page.text()).includes("NexaSales"));
const anonymous = await fetch(`${WEB}/`, { redirect: "manual" });
check("signed-out visit redirected to login", [302, 307, 308].includes(anonymous.status) && (anonymous.headers.get("location") ?? "").includes("/login"), String(anonymous.status));

const signIn = (pw) =>
  fetch(`${WEB}/api/auth/login`, { method: "POST", headers: { "Content-Type": "application/json", Origin: WEB }, body: JSON.stringify({ email, password: pw }) });
check("wrong password refused", (await signIn("wrong-password")).status === 401);
const login = await signIn(password);
const setCookie = login.headers.get("set-cookie") ?? "";
const cookie = setCookie.split(";")[0];
check("sign in through the web app", login.status === 200 && cookie.startsWith("nexasales_session="), String(login.status));
check("session cookie is HttpOnly and SameSite=Strict", /HttpOnly/i.test(setCookie) && /SameSite=Strict/i.test(setCookie));

const call = (method, path, body) =>
  fetch(`${WEB}/api/backend${path}`, { method, headers: { Cookie: cookie, Origin: WEB, "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
const me = await (await call("GET", "/auth/me")).json();
check("profile shows ADMIN", me.data?.roles?.includes("ADMIN") === true);
const code = `DOCKER-${Date.now()}`;
const created = await call("POST", "/customers", { customer_code: code, customer_type: "BUSINESS", company_name: "Docker Smoke Co" });
check("create a customer through the web app", created.status === 201, String(created.status));
const customers = await (await call("GET", `/customers?search=${code}`)).json();
check("read it back", customers.data?.length === 1);
check("analytics served", (await call("GET", "/analytics/summary")).status === 200);
check("insights served", (await call("GET", "/insights/churn/summary")).status === 200);

console.log(`\nSUMMARY: ${passed}/${passed + failed} checks passed`);
process.exit(failed ? 1 : 0);
