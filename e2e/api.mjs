// Direct calls to the E2E backend (:8001) for arranging and verifying data. Test-only.
import { USERS } from "./cdp.mjs";

export const API = process.env.E2E_API_URL ?? "http://127.0.0.1:8001/api/v1";
const tokens = {};

// A kept-alive connection the server has just closed fails with ECONNRESET
// ("fetch failed"). No response was received, so the request is sent once more.
async function send(url, init) {
  try {
    return await fetch(url, init);
  } catch (error) {
    if (!(error instanceof TypeError)) throw error;
    return fetch(url, init);
  }
}

export async function apiAs(role, method, path, body) {
  if (!tokens[role]) {
    const r = await send(`${API}/auth/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(USERS[role]) });
    tokens[role] = (await r.json()).data.access_token;
  }
  const r = await send(`${API}${path}`, {
    method,
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${tokens[role]}` },
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await r.text();
  return { status: r.status, body: text ? JSON.parse(text) : null };
}

export const api = (method, path, body) => apiAs("admin", method, path, body);
export const tag = () => Date.now().toString(36).toUpperCase();
