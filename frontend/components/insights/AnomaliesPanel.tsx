"use client";

import { useCallback, useState } from "react";
import Link from "next/link";
import { ArrowDownRight, ArrowUpRight } from "lucide-react";

import { formatUtcDay, presetPeriod } from "@/components/analytics/period";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { insightsApi } from "@/lib/api/insights";
import { formatCurrency, formatDateTime, formatNumber } from "@/lib/format";
import { type ApiData, useApiData } from "@/lib/hooks/useApiData";

const RANGES = [
  { days: 30, label: "Last 30 days" },
  { days: 90, label: "Last 90 days" },
  { days: 365, label: "Last 12 months" },
];

function Direction({ direction }: { direction: "high" | "low" }) {
  const Icon = direction === "high" ? ArrowUpRight : ArrowDownRight;
  return (
    <span className="inline-flex items-center gap-1 text-slate-700">
      <Icon size={14} aria-hidden />
      {direction === "high" ? "Higher" : "Lower"}
    </span>
  );
}

function Unavailable({ reason }: { reason: string | null }) {
  return <p className="px-6 py-6 text-sm text-slate-600">{reason}</p>;
}

function Body<T extends { available: boolean; reason: string | null }>({ result, children }: { result: ApiData<T>; children: (data: T) => React.ReactNode }) {
  if (!result.data) return result.error ? <ErrorState error={result.error} onRetry={result.reload} /> : <LoadingState label="Checking..." />;
  if (!result.data.available) return <Unavailable reason={result.data.reason} />;
  return <>{children(result.data)}</>;
}

/** Sales days and orders that stand out from recent history. */
export default function AnomaliesPanel() {
  const [days, setDays] = useState(90);
  const period = presetPeriod(days);
  const unusualDays = useApiData(
    useCallback((signal: AbortSignal) => insightsApi.unusualDays(presetPeriod(days), signal), [days]),
  );
  const unusualOrders = useApiData(
    useCallback((signal: AbortSignal) => insightsApi.unusualOrders(presetPeriod(days), signal), [days]),
  );

  return (
    <section className="space-y-4" data-testid="anomalies-panel">
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-3">
        <div>
          <h3 className="text-lg font-semibold text-slate-900">Unusual activity</h3>
          <p className="text-sm text-slate-500">
            Flagged when far from the typical value (robust z-score above 3.5), {formatUtcDay(period.date_from)} – {formatUtcDay(period.date_to)}
          </p>
        </div>
        <select
          value={days}
          onChange={(e) => setDays(Number(e.target.value))}
          aria-label="Anomaly period"
          className="border border-slate-200 rounded-lg px-3 py-2 text-sm text-slate-600"
        >
          {RANGES.map((r) => (
            <option key={r.days} value={r.days}>
              {r.label}
            </option>
          ))}
        </select>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden" data-testid="unusual-days">
          <div className="px-6 py-4 border-b border-slate-100">
            <h4 className="text-base font-semibold text-slate-900">Unusual sales days</h4>
            <p className="text-sm text-slate-500">Each day&apos;s order value against the 28 days before it</p>
          </div>
          <Body result={unusualDays}>
            {(d) =>
              d.days.length === 0 ? (
                <p className="px-6 py-6 text-sm text-slate-600" data-testid="unusual-days-none">
                  None of the {formatNumber(d.scored_days)} days checked stands out.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left" data-testid="unusual-days-table">
                    <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                      <tr>
                        <th className="px-6 py-3">Day</th>
                        <th className="px-6 py-3">Direction</th>
                        <th className="px-6 py-3 text-right">Order value</th>
                        <th className="px-6 py-3 text-right">Typical</th>
                        <th className="px-6 py-3 text-right">Score</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {d.days.map((day) => (
                        <tr key={day.day}>
                          <td className="px-6 py-3 text-sm text-slate-800 whitespace-nowrap">{formatUtcDay(day.day)}</td>
                          <td className="px-6 py-3 text-sm">
                            <Direction direction={day.direction} />
                          </td>
                          <td className="px-6 py-3 text-sm text-slate-900 text-right">{formatCurrency(day.order_value)}</td>
                          <td className="px-6 py-3 text-sm text-slate-600 text-right">{formatCurrency(day.expected_value)}</td>
                          <td className="px-6 py-3 text-sm text-slate-600 text-right">{day.score.toFixed(1)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )
            }
          </Body>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden" data-testid="unusual-orders">
          <div className="px-6 py-4 border-b border-slate-100">
            <h4 className="text-base font-semibold text-slate-900">Unusual orders</h4>
            <p className="text-sm text-slate-500">
              Order totals against the past year&apos;s orders
              {unusualOrders.data?.typical_order_value != null && ` (typical ${formatCurrency(unusualOrders.data.typical_order_value)})`}
            </p>
          </div>
          <Body result={unusualOrders}>
            {(d) =>
              d.orders.length === 0 ? (
                <p className="px-6 py-6 text-sm text-slate-600" data-testid="unusual-orders-none">
                  None of the {formatNumber(d.scored_orders)} orders checked stands out.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left" data-testid="unusual-orders-table">
                    <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                      <tr>
                        <th className="px-6 py-3">Order</th>
                        <th className="px-6 py-3">Customer</th>
                        <th className="px-6 py-3">Direction</th>
                        <th className="px-6 py-3 text-right">Total</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {d.orders.map((o) => (
                        <tr key={o.order_id}>
                          <td className="px-6 py-3 text-sm">
                            <Link href={`/orders?view=${o.order_id}`} className="font-medium text-blue-700 hover:underline">
                              {o.order_number}
                            </Link>
                            <span className="block text-xs text-slate-500">{formatDateTime(o.order_date)}</span>
                          </td>
                          <td className="px-6 py-3 text-sm text-slate-700">{`${o.customer_name} (${o.customer_code})`}</td>
                          <td className="px-6 py-3 text-sm">
                            <Direction direction={o.direction} />
                          </td>
                          <td className="px-6 py-3 text-sm text-slate-900 text-right">{formatCurrency(o.total_amount)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )
            }
          </Body>
        </div>
      </div>
    </section>
  );
}
