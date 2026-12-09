// Direct calls to the E2E backend (:8001) for arranging and verifying data. Test-only.
import { USERS } from "./cdp.mjs";

export const API = process.env.E2E_API_URL ?? "http://127.0.0.1:8001/api/v1";
const tokens = {};

export async function apiAs(role, method, path, body) {
  if (!tokens[role]) {
    const r = await fetch(`${API}/auth/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(USERS[role]) });
    tokens[role] = (await r.json()).data.access_token;
  }
  const r = await fetch(`${API}${path}`, {
    method,
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${tokens[role]}` },
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await r.text();
  return { status: r.status, body: text ? JSON.parse(text) : null };
}

export const api = (method, path, body) => apiAs("admin", method, path, body);
export const tag = () => Date.now().toString(36).toUpperCase();
