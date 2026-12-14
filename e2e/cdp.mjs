// Minimal Chrome DevTools Protocol driver (no dependencies). Test-only.
// Never logs passwords or cookie values.
import { spawn } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
export const BASE = process.env.E2E_FRONTEND_URL ?? "http://127.0.0.1:3001";
export const USERS = JSON.parse(readFileSync(join(HERE, "users.json"), "utf8"));
const CHROME = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const PORT = 9333;

export const results = [];
export function check(name, ok, info = "") {
  results.push([name, !!ok]);
  console.log(`[${ok ? "PASS" : "FAIL"}] ${name}${info ? ` (${info})` : ""}`);
  return !!ok;
}
export function summary() {
  const passed = results.filter(([, ok]) => ok).length;
  console.log(`\nSUMMARY: ${passed}/${results.length} checks passed`);
  return passed === results.length;
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export async function launch() {
  const profile = mkdtempSync(join(tmpdir(), "nexa-cdp-"));
  const proc = spawn(CHROME, [
    "--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`,
    "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--window-size=1400,1000", "about:blank",
  ], { stdio: "ignore" });

  let targets;
  for (let i = 0; i < 50; i++) {
    try { targets = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json(); if (targets.length) break; } catch { /* starting */ }
    await sleep(200);
  }
  const page = targets.find((t) => t.type === "page");
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });

  let nextId = 1;
  const pending = new Map();
  const listeners = [];
  const consoleErrors = [];
  const networkErrors = [];
  ws.onmessage = (event) => {
    const msg = JSON.parse(event.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      msg.error ? reject(new Error(msg.error.message)) : resolve(msg.result);
      return;
    }
    if (msg.method === "Runtime.exceptionThrown") {
      consoleErrors.push(`exception: ${msg.params.exceptionDetails?.exception?.description ?? msg.params.exceptionDetails?.text}`);
    }
    if (msg.method === "Runtime.consoleAPICalled" && msg.params.type === "error") {
      consoleErrors.push(`console.error: ${msg.params.args.map((a) => a.value ?? a.description ?? "").join(" ")}`);
    }
    if (msg.method === "Log.entryAdded" && msg.params.entry.level === "error") {
      // HTTP error responses (e.g. an expected 409) are logged by the browser's
      // network layer; they are not script errors.
      const target = msg.params.entry.source === "network" ? networkErrors : consoleErrors;
      target.push(`log: ${msg.params.entry.text} ${msg.params.entry.url ?? ""}`);
    }
    for (const l of listeners) l(msg);
  };
  const send = (method, params = {}) =>
    new Promise((resolve, reject) => {
      const id = nextId++;
      pending.set(id, { resolve, reject });
      ws.send(JSON.stringify({ id, method, params }));
    });

  await send("Page.enable");
  await send("Runtime.enable");
  await send("Log.enable");
  await send("Network.enable");

  const b = {
    send,
    consoleErrors,
    networkErrors,
    async goto(path) {
      const loaded = new Promise((res) => {
        const l = (m) => { if (m.method === "Page.loadEventFired") { listeners.splice(listeners.indexOf(l), 1); res(); } };
        listeners.push(l);
      });
      await send("Page.navigate", { url: BASE + path });
      await Promise.race([loaded, sleep(60000)]);
    },
    async eval(expression) {
      const r = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
      if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? "evaluate failed");
      return r.result.value;
    },
    async waitFor(expression, timeout = 30000, label = expression) {
      const end = Date.now() + timeout;
      while (Date.now() < end) {
        try { if (await b.eval(`Boolean(${expression})`)) return true; } catch { /* page changing */ }
        await sleep(150);
      }
      console.log(`  (timed out waiting for: ${label})`);
      return false;
    },
    // React attaches __reactProps$ keys to DOM nodes once hydrated/rendered.
    hydrated(selector) {
      return b.waitFor(`(() => { const el = document.querySelector(${JSON.stringify(selector)}); return el && Object.keys(el).some(k => k.startsWith("__reactProps")); })()`, 30000, `hydrated ${selector}`);
    },
    text: () => b.eval("document.body ? document.body.innerText : ''"),
    path: () => b.eval("location.pathname + location.search"),
    // Fill a React-controlled input/select/textarea.
    async fill(selector, value) {
      return b.eval(`(() => {
        const el = document.querySelector(${JSON.stringify(selector)});
        if (!el) return false;
        const proto = el.tagName === "SELECT" ? HTMLSelectElement.prototype : el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
        Object.getOwnPropertyDescriptor(proto, "value").set.call(el, ${JSON.stringify(String(value))});
        el.dispatchEvent(new Event(el.tagName === "SELECT" ? "change" : "input", { bubbles: true }));
        return true;
      })()`);
    },
    async click(selector) {
      return b.eval(`(() => { const el = document.querySelector(${JSON.stringify(selector)}); if (!el) return false; el.click(); return true; })()`);
    },
    // Click the first button/link whose visible text matches exactly (trimmed).
    async clickText(text, scope = "document") {
      return b.eval(`(() => {
        const els = [...${scope}.querySelectorAll("button, a")].filter((e) => e.innerText.trim() === ${JSON.stringify(text)} && !e.disabled);
        if (!els.length) return false; els[0].click(); return true;
      })()`);
    },
    async cookieFlags() {
      const { cookies } = await send("Network.getCookies", { urls: [BASE] });
      const c = cookies.find((x) => x.name === "nexasales_session");
      return c ? { httpOnly: c.httpOnly, sameSite: c.sameSite, secure: c.secure } : null;
    },
    // Any cookie of the web app, with its flags (Day 30).
    async cookie(name) {
      const { cookies } = await send("Network.getCookies", { urls: [BASE] });
      return cookies.find((x) => x.name === name) ?? null;
    },
    async deleteCookie(name) {
      await send("Network.deleteCookies", { name, url: BASE });
    },
    async setCookie(name, value) {
      await send("Network.setCookie", { name, value, url: BASE, path: "/", httpOnly: true, sameSite: "Strict" });
    },
    async jsCanSeeCookie() {
      return b.eval("document.cookie.includes('nexasales_session')");
    },
    async login(role) {
      await b.goto("/login");
      await b.hydrated("button[type=submit]");
      await b.fill("#email", USERS[role].email);
      await b.fill("#password", USERS[role].password);
      await b.click("button[type=submit]");
      return b.waitFor("location.pathname === '/' && document.body.innerText.includes('Business Overview')", 30000, "dashboard after login");
    },
    async logout() {
      await b.hydrated("button[aria-label='Account menu']");
      await b.click("button[aria-label='Account menu']");
      await b.waitFor("[...document.querySelectorAll('button')].some(e => e.innerText.includes('Sign out'))");
      await b.clickText("Sign out");
      return b.waitFor("location.pathname === '/login'", 15000, "login page after sign out");
    },
    async close() {
      // The browser may drop the socket before it answers; never wait forever.
      try { await Promise.race([send("Browser.close"), sleep(3000)]); } catch { /* closing */ }
      ws.close();
      await sleep(500);
      proc.kill();
      try { rmSync(profile, { recursive: true, force: true }); } catch { /* locked */ }
    },
  };
  return b;
}
