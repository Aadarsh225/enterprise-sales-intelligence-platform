"use client";

import { useCallback, useState } from "react";
import Link from "next/link";
import { ArrowLeft, Info } from "lucide-react";

import SessionGate from "@/components/auth/SessionGate";
import ClustersPanel from "@/components/analytics/ClustersPanel";
import { formatUtcDay, todayUtc } from "@/components/analytics/period";
import ListToolbar from "@/components/ui/ListToolbar";
import Pager from "@/components/ui/Pager";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { analyticsApi } from "@/lib/api/analytics";
import type { RfmSegment } from "@/lib/api/types";
import { formatCurrency, formatNumber } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";

const PAGE_SIZE = 25;

/** Share of customers in a segment: a thin bar beside the number, which carries the value. */
function ShareBar({ percent }: { percent: number }) {
  return (
    <div className="flex items-center justify-end gap-3">
      <div className="h-2 w-24 rounded-full bg-slate-100 overflow-hidden" aria-hidden>
        <div className="h-full rounded-full bg-blue-600" style={{ width: `${Math.min(100, percent)}%` }} />
      </div>
      <span className="w-12 text-right">{percent.toFixed(1)}%</span>
    </div>
  );
}

function Segments() {
  const [asOf, setAsOf] = useState(todayUtc);
  const [segment, setSegment] = useState<RfmSegment | "">("");
  const [offset, setOffset] = useState(0);

  const summary = useApiData(useCallback((signal: AbortSignal) => analyticsApi.segments({ as_of: asOf }, signal), [asOf]));
  const customers = useApiData(
    useCallback(
      (signal: AbortSignal) => analyticsApi.rfm({ as_of: asOf, segment: segment || undefined, limit: PAGE_SIZE, offset }, signal),
      [asOf, segment, offset],
    ),
  );
  const page = customers.data;

  const chooseSegment = (next: RfmSegment | "") => {
    setSegment(next);
    setOffset(0);
  };

  return (
    <div className="space-y-6">
      <Link href="/analytics" className="inline-flex items-center gap-1 text-sm text-slate-600 hover:text-slate-900">
        <ArrowLeft size={16} /> Analytics
      </Link>
      <ListToolbar
        title="Customer segments"
        subtitle="Customers grouped by how recently, how often and how much they order (RFM)"
        onRefresh={() => {
          summary.reload();
          customers.reload();
        }}
        refreshing={summary.loading || customers.loading}
        actions={
          <label className="flex items-center gap-2 text-sm text-slate-600">
            As of
            <input
              type="date"
              value={asOf}
              max={todayUtc()}
              required
              onChange={(e) => {
                if (!e.target.value) return;
                setAsOf(e.target.value);
                setOffset(0);
              }}
              className="border border-slate-200 rounded-lg px-3 py-2 text-sm"
            />
          </label>
        }
      />

      <div className="flex items-start gap-3 rounded-lg border border-blue-100 bg-blue-50 px-4 py-3 text-sm text-blue-800">
        <Info size={18} className="mt-0.5 shrink-0" />
        <p>
          Every customer with a non-cancelled order up to the chosen day is scored 1–5 on recency (days since the last order), frequency
          (number of orders) and monetary value (total spend), relative to the other customers. The segment comes from the recency and
          frequency scores.
        </p>
      </div>

      <section className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden" data-testid="segments-panel">
        <div className="px-6 py-4 border-b border-slate-100">
          <h3 className="text-base font-semibold text-slate-900">Segments</h3>
          <p className="text-sm text-slate-500">
            {summary.data
              ? `${formatNumber(summary.data.customers)} scored customer${summary.data.customers === 1 ? "" : "s"} as of ${formatUtcDay(summary.data.as_of)}`
              : "Scoring customers..."}
          </p>
        </div>
        {!summary.data ? (
          summary.error ? <ErrorState error={summary.error} onRetry={summary.reload} /> : <LoadingState label="Loading segments..." />
        ) : summary.data.customers === 0 ? (
          <EmptyState title="No customers to score" description="Segments appear once customers have placed orders." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left" data-testid="segments-table">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-3">Segment</th>
                  <th className="px-6 py-3 text-right">Customers</th>
                  <th className="px-6 py-3 text-right">Share</th>
                  <th className="px-6 py-3 text-right">Spend</th>
                  <th className="px-6 py-3 text-right">Avg. days since order</th>
                  <th className="px-6 py-3 text-right">Avg. orders</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {summary.data.segments.map((s) => (
                  <tr key={s.segment} className={s.customers === 0 ? "text-slate-400" : "text-slate-700"}>
                    <td className="px-6 py-3 text-sm">
                      <button
                        type="button"
                        disabled={s.customers === 0}
                        onClick={() => chooseSegment(s.segment)}
                        className="font-medium text-left text-slate-900 hover:text-blue-700 disabled:text-slate-400 disabled:cursor-default"
                      >
                        {s.segment}
                      </button>
                      <p className="text-xs text-slate-500">{s.description}</p>
                    </td>
                    <td className="px-6 py-3 text-sm text-right">{formatNumber(s.customers)}</td>
                    <td className="px-6 py-3 text-sm">
                      <ShareBar percent={s.share_percent} />
                    </td>
                    <td className="px-6 py-3 text-sm text-right">{formatCurrency(s.monetary)}</td>
                    <td className="px-6 py-3 text-sm text-right">{s.average_recency_days === null ? "—" : formatNumber(s.average_recency_days)}</td>
                    <td className="px-6 py-3 text-sm text-right">{s.average_frequency === null ? "—" : formatNumber(s.average_frequency)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden" data-testid="rfm-panel">
        <div className="px-6 py-4 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h3 className="text-base font-semibold text-slate-900">Scored customers</h3>
            <p className="text-sm text-slate-500">Highest spend first</p>
          </div>
          <select
            value={segment}
            onChange={(e) => chooseSegment(e.target.value as RfmSegment | "")}
            aria-label="Segment"
            className="border border-slate-200 rounded-lg px-3 py-2 text-sm text-slate-600"
          >
            <option value="">All segments</option>
            {(summary.data?.segments ?? []).map((s) => (
              <option key={s.segment} value={s.segment}>
                {s.segment}
              </option>
            ))}
          </select>
        </div>
        {!page ? (
          customers.error ? <ErrorState error={customers.error} onRetry={customers.reload} /> : <LoadingState label="Loading customers..." />
        ) : page.total === 0 ? (
          <EmptyState title="No customers" description={segment ? "No customer is in this segment." : "No customer has placed an order yet."} />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-left" data-testid="rfm-table">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                  <tr>
                    <th className="px-6 py-3">Customer</th>
                    <th className="px-6 py-3">Segment</th>
                    <th className="px-6 py-3 text-right" title="Recency, frequency and monetary scores, 1–5 each">
                      RFM
                    </th>
                    <th className="px-6 py-3 text-right">Last order</th>
                    <th className="px-6 py-3 text-right">Orders</th>
                    <th className="px-6 py-3 text-right">Spend</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {page.items.map((c) => (
                    <tr key={c.customer_id}>
                      <td className="px-6 py-3 text-sm font-medium text-slate-800">{`${c.name} (${c.customer_code})`}</td>
                      <td className="px-6 py-3 text-sm text-slate-700">{c.segment}</td>
                      <td className="px-6 py-3 text-sm text-slate-700 text-right font-mono">{c.rfm_score}</td>
                      <td className="px-6 py-3 text-sm text-slate-700 text-right">
                        {formatUtcDay(c.last_order_date)}
                        <span className="block text-xs text-slate-500">
                          {c.recency_days} day{c.recency_days === 1 ? "" : "s"} ago
                        </span>
                      </td>
                      <td className="px-6 py-3 text-sm text-slate-700 text-right">{formatNumber(c.frequency)}</td>
                      <td className="px-6 py-3 text-sm text-slate-900 text-right">{formatCurrency(c.monetary)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="px-6 py-4 border-t border-slate-100">
              <Pager
                offset={page.offset}
                limit={PAGE_SIZE}
                total={page.total}
                busy={customers.loading || page.offset !== offset}
                label="Scored customers"
                onChange={setOffset}
              />
            </div>
          </>
        )}
      </section>

      <ClustersPanel asOf={asOf} />
    </div>
  );
}

export default function CustomerSegmentsPage() {
  return (
    <SessionGate>
      <Segments />
    </SessionGate>
  );
}
