"use client";

import { Fragment, useCallback, useState } from "react";

import SessionGate from "@/components/auth/SessionGate";
import ListToolbar from "@/components/ui/ListToolbar";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { auditLogsApi } from "@/lib/api/audit-logs";
import type { AuditAction, AuditLogEntry, AuditValues } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";

const PAGE_SIZE = 50;

const RESOURCE_LABELS: Record<string, string> = {
  users: "Users",
  customers: "Customers",
  customer_addresses: "Customer addresses",
  categories: "Categories",
  suppliers: "Suppliers",
  products: "Products",
  orders: "Orders",
  payments: "Payments",
  departments: "Departments",
  employees: "Employees",
  sales_targets: "Sales targets",
};

const ACTION_LABELS: Record<AuditAction, string> = {
  CREATE: "Created",
  UPDATE: "Updated",
  DELETE: "Deleted",
  LOGIN: "Signed in",
  LOGIN_FAILED: "Sign-in failed",
  LOGOUT: "Signed out",
  ROLE_ASSIGNED: "Role assigned",
  ROLE_REVOKED: "Role removed",
  REFRESH_TOKEN_REUSED: "Reused session token blocked",
};

const ACTION_STYLES: Record<AuditAction, string> = {
  CREATE: "bg-emerald-50 text-emerald-700",
  UPDATE: "bg-blue-50 text-blue-700",
  DELETE: "bg-red-50 text-red-700",
  LOGIN: "bg-slate-100 text-slate-700",
  LOGIN_FAILED: "bg-amber-50 text-amber-700",
  LOGOUT: "bg-slate-100 text-slate-700",
  ROLE_ASSIGNED: "bg-violet-50 text-violet-700",
  ROLE_REVOKED: "bg-violet-50 text-violet-700",
  REFRESH_TOKEN_REUSED: "bg-red-50 text-red-700",
};

const selectClass = "rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700";

function display(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function fieldLabel(key: string): string {
  return key.replace(/_/g, " ");
}

/** The fields an entry touched, with their values before and after. */
function changes(entry: AuditLogEntry): { field: string; before: unknown; after: unknown }[] {
  const before: AuditValues = entry.old_values ?? {};
  const after: AuditValues = entry.new_values ?? {};
  const fields = Array.from(new Set([...Object.keys(before), ...Object.keys(after)])).sort();
  return fields.map((field) => ({ field, before: before[field], after: after[field] }));
}

function ChangeTable({ entry }: { entry: AuditLogEntry }) {
  const rows = changes(entry);
  if (rows.length === 0) return <p className="text-sm text-slate-500">No field values were recorded.</p>;
  const showBefore = entry.old_values !== null;
  const showAfter = entry.new_values !== null;
  return (
    <table className="w-full text-left text-sm" aria-label="Recorded values">
      <thead className="text-xs uppercase text-slate-500">
        <tr>
          <th className="py-2 pr-4">Field</th>
          {showBefore && <th className="py-2 pr-4">Before</th>}
          {showAfter && <th className="py-2">After</th>}
        </tr>
      </thead>
      <tbody className="divide-y divide-slate-100">
        {rows.map((row) => (
          <tr key={row.field} data-testid="audit-change">
            <td className="py-2 pr-4 font-medium text-slate-700 capitalize">{fieldLabel(row.field)}</td>
            {showBefore && <td className="py-2 pr-4 text-slate-500 break-all">{display(row.before)}</td>}
            {showAfter && <td className="py-2 text-slate-900 break-all">{display(row.after)}</td>}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/**
 * Read-only audit trail for administrators: who created, changed or deleted
 * which record, and every sign-in attempt. Filtering and paging run on the
 * server, so the page never loads the whole log.
 */
function AuditLog() {
  const [resourceType, setResourceType] = useState("");
  const [action, setAction] = useState<AuditAction | "">("");
  const [offset, setOffset] = useState(0);
  const [expanded, setExpanded] = useState<string | null>(null);

  const loader = useCallback(
    (signal: AbortSignal) =>
      auditLogsApi.list(
        { resource_type: resourceType || undefined, action: action || undefined, limit: PAGE_SIZE, offset },
        signal,
      ),
    [resourceType, action, offset],
  );
  const log = useApiData(loader);

  const page = log.data;
  const total = page?.total ?? 0;
  // The range follows the loaded page, not the page being requested.
  const shown = page?.offset ?? 0;
  const first = total === 0 ? 0 : shown + 1;
  const last = Math.min(shown + PAGE_SIZE, total);
  const busy = log.loading || (page !== undefined && page.offset !== offset);

  return (
    <div className="space-y-6">
      <ListToolbar
        title="Audit log"
        subtitle={page ? `${total} recorded event${total === 1 ? "" : "s"}` : "Who changed what, and when"}
        onRefresh={log.reload}
        refreshing={log.loading}
      />

      <div className="flex flex-wrap items-center gap-3">
        <select
          aria-label="Filter by resource"
          className={selectClass}
          value={resourceType}
          onChange={(e) => {
            setResourceType(e.target.value);
            setOffset(0);
          }}
        >
          <option value="">All resources</option>
          {Object.entries(RESOURCE_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <select
          aria-label="Filter by action"
          className={selectClass}
          value={action}
          onChange={(e) => {
            setAction(e.target.value as AuditAction | "");
            setOffset(0);
          }}
        >
          <option value="">All actions</option>
          {(Object.keys(ACTION_LABELS) as AuditAction[]).map((value) => (
            <option key={value} value={value}>
              {ACTION_LABELS[value]}
            </option>
          ))}
        </select>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        {log.loading && !page ? (
          <LoadingState label="Loading audit log..." />
        ) : log.error && !page ? (
          <ErrorState error={log.error} onRetry={log.reload} />
        ) : !page || page.items.length === 0 ? (
          <EmptyState
            title={resourceType || action ? "No matching events" : "No events recorded yet"}
            description="Changes made through NexaSales and sign-in attempts appear here."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-4">When</th>
                  <th className="px-6 py-4">User</th>
                  <th className="px-6 py-4">Action</th>
                  <th className="px-6 py-4">Resource</th>
                  <th className="px-6 py-4">IP address</th>
                  <th className="px-6 py-4 text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {page.items.map((entry) => {
                  const open = expanded === entry.id;
                  return (
                    <Fragment key={entry.id}>
                      <tr className="hover:bg-slate-50" data-testid="audit-row">
                        <td className="px-6 py-4 text-sm text-slate-600 whitespace-nowrap">{formatDateTime(entry.created_at)}</td>
                        <td className="px-6 py-4 text-sm">
                          {entry.user_email ? (
                            <>
                              <p className="font-medium text-slate-800">{entry.user_name || entry.user_email}</p>
                              <p className="text-xs text-slate-500">{entry.user_email}</p>
                            </>
                          ) : (
                            <span className="text-slate-500">Anonymous</span>
                          )}
                        </td>
                        <td className="px-6 py-4">
                          <span className={`px-3 py-1 rounded-full text-xs font-medium ${ACTION_STYLES[entry.action]}`}>
                            {ACTION_LABELS[entry.action] ?? entry.action}
                          </span>
                        </td>
                        <td className="px-6 py-4 text-sm text-slate-700">
                          <p>{RESOURCE_LABELS[entry.resource_type] ?? entry.resource_type}</p>
                          {entry.resource_id && (
                            <p className="text-xs font-mono text-slate-400" title={entry.resource_id}>
                              {entry.resource_id.slice(0, 8)}
                            </p>
                          )}
                        </td>
                        <td className="px-6 py-4 text-sm font-mono text-slate-500">{entry.ip_address ?? "—"}</td>
                        <td className="px-6 py-4 text-right">
                          <button
                            type="button"
                            aria-expanded={open}
                            onClick={() => setExpanded(open ? null : entry.id)}
                            className="text-sm font-medium text-blue-600 hover:underline"
                          >
                            {open ? "Hide" : "Show"} details
                          </button>
                        </td>
                      </tr>
                      {open && (
                        <tr className="bg-slate-50">
                          <td colSpan={6} className="px-6 py-4">
                            <ChangeTable entry={entry} />
                            {entry.user_agent && (
                              <p className="mt-3 text-xs text-slate-400 break-all">User agent: {entry.user_agent}</p>
                            )}
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {page && total > 0 && (
        <div className="flex items-center justify-between text-sm text-slate-600">
          <p data-testid="audit-range">
            Showing {first}–{last} of {total}
          </p>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={shown === 0 || busy}
              onClick={() => setOffset(Math.max(0, shown - PAGE_SIZE))}
              className="rounded-lg border border-slate-200 bg-white px-3 py-2 font-medium disabled:opacity-50"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={last >= total || busy}
              onClick={() => setOffset(shown + PAGE_SIZE)}
              className="rounded-lg border border-slate-200 bg-white px-3 py-2 font-medium disabled:opacity-50"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export default function AuditPage() {
  return (
    <SessionGate>
      <AuditLog />
    </SessionGate>
  );
}
