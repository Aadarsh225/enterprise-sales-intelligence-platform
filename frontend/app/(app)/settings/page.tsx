"use client";

import { Info } from "lucide-react";

import { useCurrentUser } from "@/components/auth/AuthProvider";
import SessionGate from "@/components/auth/SessionGate";
import DetailList from "@/components/ui/DetailList";

const RESOURCES = [
  { key: "customer", label: "Customers" },
  { key: "product", label: "Products" },
  { key: "order", label: "Orders" },
  { key: "employee", label: "Employees & departments" },
  { key: "target", label: "Sales targets" },
] as const;
const ACTIONS = ["read", "create", "update", "delete"] as const;

const sessionEnds = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeStyle: "short" });

/** Account details from GET /auth/me. Nothing here is editable: the API has no profile endpoints yet. */
function Settings() {
  const user = useCurrentUser();
  const name = [user.first_name, user.last_name].filter(Boolean).join(" ") || "—";

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h2 className="text-2xl font-bold text-slate-900">Settings</h2>
        <p className="text-sm text-slate-500 mt-1">Your account and access</p>
      </div>

      <section className="bg-white rounded-xl border border-slate-200 shadow-sm p-6">
        <h3 className="text-base font-semibold text-slate-900 mb-4">Account</h3>
        <DetailList
          items={[
            { label: "Name", value: name },
            { label: "Email", value: user.email },
            { label: "Roles", value: user.roles.length ? user.roles.join(", ") : "No role assigned" },
            { label: "Session expires", value: sessionEnds.format(new Date(user.exp * 1000)) },
          ]}
        />
      </section>

      <section className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-100">
          <h3 className="text-base font-semibold text-slate-900">Permissions</h3>
          <p className="text-sm text-slate-500">Granted by your roles. The server checks every request against them.</p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left" data-testid="permissions-table">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-6 py-3">Area</th>
                {ACTIONS.map((action) => (
                  <th key={action} className="px-6 py-3 text-center capitalize">
                    {action === "read" ? "View" : action}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {RESOURCES.map((resource) => (
                <tr key={resource.key}>
                  <td className="px-6 py-3 text-sm font-medium text-slate-800">{resource.label}</td>
                  {ACTIONS.map((action) => {
                    const granted = user.permissions.includes(`${resource.key}:${action}`);
                    return (
                      <td key={action} className="px-6 py-3 text-center text-sm">
                        <span className={granted ? "text-green-700 font-medium" : "text-slate-400"}>{granted ? "Allowed" : "—"}</span>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <div className="flex items-start gap-3 rounded-lg border border-slate-200 bg-white px-4 py-3 text-sm text-slate-600">
        <Info size={18} className="mt-0.5 shrink-0 text-slate-400" />
        <p>
          Changing your name, password or roles is not available here yet. Ask an administrator to update roles; changes apply the next
          time you sign in or reload the page.
        </p>
      </div>
    </div>
  );
}

export default function SettingsPage() {
  return (
    <SessionGate>
      <Settings />
    </SessionGate>
  );
}
