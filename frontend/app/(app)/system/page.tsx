"use client";

import SessionGate from "@/components/auth/SessionGate";
import ListToolbar from "@/components/ui/ListToolbar";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { monitoringApi } from "@/lib/api/monitoring";
import type { MonitoringMetrics } from "@/lib/api/types";
import { formatDateTime, formatNumber } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";

const MAX_ROUTES = 25;

function formatUptime(seconds: number): string {
  const s = Math.floor(seconds);
  const days = Math.floor(s / 86400);
  const hours = Math.floor((s % 86400) / 3600);
  const minutes = Math.floor((s % 3600) / 60);
  if (days > 0) return `${days}d ${hours}h`;
  if (hours > 0) return `${hours}h ${minutes}m`;
  if (minutes > 0) return `${minutes}m`;
  return `${s}s`;
}

function formatMs(value: number): string {
  return `${value.toLocaleString(undefined, { maximumFractionDigits: 1 })} ms`;
}

function Tile({ label, value, detail, testId }: { label: string; value: string; detail?: string; testId: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4" data-testid={testId}>
      <p className="text-sm text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold text-slate-900">{value}</p>
      {detail && <p className="mt-1 text-xs text-slate-500">{detail}</p>}
    </div>
  );
}

function StatusBadge({ ok, label }: { ok: boolean; label: string }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${
        ok ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"
      }`}
    >
      <span aria-hidden="true">{ok ? "●" : "▲"}</span>
      {label}
    </span>
  );
}

function SystemStatus({ metrics }: { metrics: MonitoringMetrics }) {
  const { service, database, requests } = metrics;
  const databaseOk = database.status === "connected";
  const pool = database.pool;
  const routes = requests.routes.slice(0, MAX_ROUTES);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3 text-sm text-slate-600">
        <StatusBadge ok label="API running" />
        <StatusBadge ok={databaseOk} label={databaseOk ? "Database connected" : "Database unavailable"} />
        <span>
          {service.name} {service.version} · {service.environment} · Python {service.python}
        </span>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Tile
          testId="system-uptime"
          label="Uptime"
          value={formatUptime(requests.uptime_seconds)}
          detail={`Since ${formatDateTime(requests.started_at)} · worker ${requests.pid}`}
        />
        <Tile testId="system-requests" label="Requests handled" value={formatNumber(requests.requests_total)} />
        <Tile
          testId="system-client-errors"
          label="Client errors (4xx)"
          value={formatNumber(requests.client_errors_total)}
          detail="Rejected requests, e.g. not signed in or not found"
        />
        <Tile
          testId="system-server-errors"
          label="Server errors (5xx)"
          value={formatNumber(requests.server_errors_total)}
          detail="Failures inside the API; check the logs"
        />
      </div>

      <section className="rounded-xl border border-slate-200 bg-white p-4">
        <h2 className="text-sm font-semibold text-slate-900">Database connection pool</h2>
        <dl className="mt-3 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
          {(
            [
              ["Pool size", pool.size],
              ["In use", pool.checkedout],
              ["Idle", pool.checkedin],
              ["Overflow", pool.overflow],
            ] as const
          ).map(([label, value]) => (
            <div key={label}>
              <dt className="text-slate-500">{label}</dt>
              <dd className="font-medium text-slate-900">{value ?? "—"}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white">
        <div className="border-b border-slate-100 p-4">
          <h2 className="text-sm font-semibold text-slate-900">Requests by endpoint</h2>
          <p className="mt-1 text-xs text-slate-500">
            Most requested first{requests.routes.length > MAX_ROUTES ? ` (top ${MAX_ROUTES} of ${requests.routes.length})` : ""}. Counts
            reset when the API restarts.
          </p>
        </div>
        {routes.length === 0 ? (
          <div className="p-4">
            <EmptyState title="No requests recorded yet" />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm" aria-label="Requests by endpoint">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-2">Endpoint</th>
                  <th className="px-4 py-2 text-right">Requests</th>
                  <th className="px-4 py-2 text-right">4xx</th>
                  <th className="px-4 py-2 text-right">5xx</th>
                  <th className="px-4 py-2 text-right">Average</th>
                  <th className="px-4 py-2 text-right">Slowest</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {routes.map((route) => (
                  <tr key={`${route.method} ${route.route}`} data-testid="system-route">
                    <td className="px-4 py-2 font-mono text-xs text-slate-700">
                      <span className="font-semibold text-slate-900">{route.method}</span> {route.route}
                    </td>
                    <td className="px-4 py-2 text-right tabular-nums">{formatNumber(route.count)}</td>
                    <td className="px-4 py-2 text-right tabular-nums">{formatNumber(route.client_errors)}</td>
                    <td className={`px-4 py-2 text-right tabular-nums ${route.server_errors > 0 ? "font-semibold text-red-700" : ""}`}>
                      {formatNumber(route.server_errors)}
                    </td>
                    <td className="whitespace-nowrap px-4 py-2 text-right tabular-nums">{formatMs(route.avg_ms)}</td>
                    <td className="whitespace-nowrap px-4 py-2 text-right tabular-nums">{formatMs(route.max_ms)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

/** Administrators only: API health, database pool and per-endpoint request metrics. */
function SystemPage() {
  const status = useApiData(monitoringApi.metrics);

  return (
    <div className="space-y-6">
      <ListToolbar
        title="System status"
        subtitle="API health and request metrics"
        onRefresh={status.reload}
        refreshing={status.loading}
      />
      {status.data ? (
        <SystemStatus metrics={status.data} />
      ) : status.error ? (
        <ErrorState error={status.error} onRetry={status.reload} />
      ) : (
        <LoadingState label="Loading system status..." />
      )}
    </div>
  );
}

export default function Page() {
  return (
    <SessionGate>
      <SystemPage />
    </SessionGate>
  );
}
