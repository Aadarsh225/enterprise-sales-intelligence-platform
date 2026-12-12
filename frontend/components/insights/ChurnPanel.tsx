"use client";

import { useCallback, useState } from "react";
import { AlertTriangle, CheckCircle2, CircleAlert } from "lucide-react";

import { formatUtcDay } from "@/components/analytics/period";
import Pager from "@/components/ui/Pager";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { insightsApi } from "@/lib/api/insights";
import type { ChurnRiskLevel } from "@/lib/api/types";
import { formatCurrency, formatNumber } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";

const PAGE_SIZE = 25;

const RISK_LABELS: Record<ChurnRiskLevel, string> = { low: "Low", medium: "Medium", high: "High" };
const RISK_STYLES: Record<ChurnRiskLevel, string> = {
  low: "bg-green-100 text-green-800",
  medium: "bg-amber-100 text-amber-800",
  high: "bg-red-100 text-red-800",
};
const RISK_ICONS = { low: CheckCircle2, medium: CircleAlert, high: AlertTriangle };

function RiskBadge({ level, risk }: { level: ChurnRiskLevel; risk?: number }) {
  const Icon = RISK_ICONS[level];
  return (
    <span className={`inline-flex items-center gap-1 whitespace-nowrap px-2.5 py-1 rounded-full text-xs font-medium ${RISK_STYLES[level]}`}>
      <Icon size={12} aria-hidden />
      {RISK_LABELS[level]}
      {risk !== undefined && ` · ${Math.round(risk * 100)}%`}
    </span>
  );
}

/** Customers ranked by how unusual their silence is for their own ordering rhythm. */
export default function ChurnPanel() {
  const [level, setLevel] = useState<ChurnRiskLevel | "">("");
  const [offset, setOffset] = useState(0);
  const summary = useApiData(useCallback((signal: AbortSignal) => insightsApi.churnSummary({}, signal), []));
  const customers = useApiData(
    useCallback((signal: AbortSignal) => insightsApi.churn({ risk_level: level || undefined, limit: PAGE_SIZE, offset }, signal), [level, offset]),
  );
  const s = summary.data;
  const page = customers.data;

  return (
    <section className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden" data-testid="churn-panel">
      <div className="px-6 py-4 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-slate-900">Churn risk</h3>
          <p className="text-sm text-slate-500">
            How unusual each customer&apos;s time since their last order is, given how often they usually order
            {s?.typical_gap_days != null && ` (typical gap across customers: ${formatNumber(s.typical_gap_days)} days)`}
          </p>
        </div>
        {s?.available && (
          <select
            value={level}
            onChange={(e) => {
              setLevel(e.target.value as ChurnRiskLevel | "");
              setOffset(0);
            }}
            aria-label="Risk level"
            className="border border-slate-200 rounded-lg px-3 py-2 text-sm text-slate-600"
          >
            <option value="">All risk levels</option>
            <option value="high">High risk</option>
            <option value="medium">Medium risk</option>
            <option value="low">Low risk</option>
          </select>
        )}
      </div>

      {!s ? (
        summary.error ? <ErrorState error={summary.error} onRetry={summary.reload} /> : <LoadingState label="Scoring customers..." />
      ) : !s.available ? (
        <div className="px-6 py-6 text-sm text-slate-600" data-testid="churn-unavailable">
          <p className="font-medium text-slate-800">No churn scores yet</p>
          <p>{s.reason}</p>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 px-6 py-4" data-testid="churn-levels">
            {[...s.levels].reverse().map((lv) => (
              <div key={lv.risk_level} className="rounded-lg border border-slate-200 p-4 space-y-1" data-testid={`churn-level-${lv.risk_level}`}>
                <RiskBadge level={lv.risk_level} />
                <p className="text-2xl font-bold text-slate-900" data-testid="churn-level-count">
                  {formatNumber(lv.customers)}
                </p>
                <p className="text-xs text-slate-500">
                  {lv.share_percent.toFixed(1)}% of customers · {formatCurrency(lv.monetary)} lifetime spend
                </p>
              </div>
            ))}
          </div>
          {!page ? (
            customers.error ? <ErrorState error={customers.error} onRetry={customers.reload} /> : <LoadingState label="Loading customers..." />
          ) : page.total === 0 ? (
            <EmptyState title="No customers" description="No customer is at this risk level." />
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-left" data-testid="churn-table">
                  <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                    <tr>
                      <th className="px-6 py-3">Customer</th>
                      <th className="px-6 py-3">Risk</th>
                      <th className="px-6 py-3 text-right">Last order</th>
                      <th className="px-6 py-3 text-right">Usual gap</th>
                      <th className="px-6 py-3 text-right">Next order expected</th>
                      <th className="px-6 py-3 text-right">Orders</th>
                      <th className="px-6 py-3 text-right">Spend</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {page.items.map((c) => (
                      <tr key={c.customer_id}>
                        <td className="px-6 py-3 text-sm font-medium text-slate-800">{`${c.name} (${c.customer_code})`}</td>
                        <td className="px-6 py-3 text-sm">
                          <RiskBadge level={c.risk_level} risk={c.churn_risk} />
                        </td>
                        <td className="px-6 py-3 text-sm text-slate-700 text-right whitespace-nowrap">
                          {formatUtcDay(c.last_order_day)}
                          <span className="block text-xs text-slate-500">
                            {c.days_since_last_order} day{c.days_since_last_order === 1 ? "" : "s"} ago
                          </span>
                        </td>
                        <td className="px-6 py-3 text-sm text-slate-700 text-right whitespace-nowrap">{formatNumber(c.expected_gap_days)} days</td>
                        <td className="px-6 py-3 text-sm text-slate-700 text-right whitespace-nowrap">
                          {formatUtcDay(c.expected_next_order)}
                          {c.days_overdue > 0 && <span className="block text-xs text-slate-500">{c.days_overdue} days overdue</span>}
                        </td>
                        <td className="px-6 py-3 text-sm text-slate-700 text-right">{formatNumber(c.orders)}</td>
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
                  label="Churn risk customers"
                  onChange={setOffset}
                />
              </div>
            </>
          )}
        </>
      )}
    </section>
  );
}
