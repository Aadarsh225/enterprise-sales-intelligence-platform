"use client";

import { useState } from "react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import type { SalesTrend, TrendGranularity, TrendPoint } from "@/lib/api/types";
import { formatCurrency, formatNumber } from "@/lib/format";

import { bucketLabel } from "./period";

type Metric = "order_value" | "orders";

const METRICS: { id: Metric; label: string }[] = [
  { id: "order_value", label: "Order value" },
  { id: "orders", label: "Orders" },
];

const GRANULARITIES: { id: TrendGranularity; label: string }[] = [
  { id: "day", label: "Daily" },
  { id: "week", label: "Weekly" },
  { id: "month", label: "Monthly" },
];

// The app's primary blue; grid and axis text stay recessive.
const SERIES = "#2563eb";
const GRID = "#e2e8f0";
const AXIS_TEXT = "#64748b";

function axisTick(value: number, money: boolean): string {
  const compact = Math.abs(value) >= 10_000;
  const text = compact
    ? new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format(value)
    : new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 }).format(value);
  return money ? `$${text}` : text;
}

interface TooltipProps {
  active?: boolean;
  payload?: { payload: TrendPoint }[];
  granularity: TrendGranularity;
}

function TrendTooltip({ active, payload, granularity }: TooltipProps) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload;
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 shadow-md text-sm">
      <p className="font-medium text-slate-900">{bucketLabel(point.period_start, granularity, true)}</p>
      <p className="text-slate-600">Order value: {formatCurrency(point.order_value)}</p>
      <p className="text-slate-600">Orders: {formatNumber(point.orders)}</p>
    </div>
  );
}

interface SalesTrendChartProps {
  trend: SalesTrend;
  granularity: TrendGranularity;
  onGranularity: (granularity: TrendGranularity) => void;
  busy: boolean;
}

/** Order value or order count per day, week or month; every bucket in the period is shown, empty ones as zero. */
export default function SalesTrendChart({ trend, granularity, onGranularity, busy }: SalesTrendChartProps) {
  const [metric, setMetric] = useState<Metric>("order_value");
  const [showTable, setShowTable] = useState(false);
  const money = metric === "order_value";
  const empty = trend.points.every((p) => p.orders === 0);

  return (
    <section className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4" data-testid="trend-panel" aria-busy={busy}>
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-slate-900">Sales trend</h3>
          <p className="text-sm text-slate-500">Non-cancelled orders by the UTC day they were placed</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex rounded-lg border border-slate-200 overflow-hidden" role="group" aria-label="Measure">
            {METRICS.map((m) => (
              <button
                key={m.id}
                type="button"
                aria-pressed={metric === m.id}
                onClick={() => setMetric(m.id)}
                className={`px-3 py-1.5 text-sm ${metric === m.id ? "bg-slate-900 text-white" : "bg-white text-slate-600 hover:bg-slate-50"}`}
              >
                {m.label}
              </button>
            ))}
          </div>
          <select
            value={granularity}
            onChange={(e) => onGranularity(e.target.value as TrendGranularity)}
            aria-label="Group by"
            className="border border-slate-200 rounded-lg px-3 py-1.5 text-sm text-slate-600"
          >
            {GRANULARITIES.map((g) => (
              <option key={g.id} value={g.id}>
                {g.label}
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={() => setShowTable((v) => !v)}
            aria-pressed={showTable}
            className="px-3 py-1.5 rounded-lg border border-slate-200 text-sm text-slate-600 hover:bg-slate-50"
          >
            {showTable ? "Show chart" : "Show table"}
          </button>
        </div>
      </div>

      {empty && (
        <p className="text-sm text-slate-500" data-testid="trend-empty">
          No orders were placed in this period.
        </p>
      )}

      {showTable ? (
        <div className="overflow-x-auto max-h-80">
          <table className="w-full text-left" data-testid="trend-table">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500 sticky top-0">
              <tr>
                <th className="px-4 py-2">Period</th>
                <th className="px-4 py-2 text-right">Orders</th>
                <th className="px-4 py-2 text-right">Order value</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {trend.points.map((p) => (
                <tr key={p.period_start}>
                  <td className="px-4 py-2 text-sm text-slate-700">{bucketLabel(p.period_start, trend.granularity, true)}</td>
                  <td className="px-4 py-2 text-sm text-slate-700 text-right">{formatNumber(p.orders)}</td>
                  <td className="px-4 py-2 text-sm text-slate-900 text-right">{formatCurrency(p.order_value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="h-[300px] w-full" data-testid="trend-chart" role="img" aria-label={`${money ? "Order value" : "Orders"} per ${trend.granularity}`}>
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={trend.points} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <defs>
                <linearGradient id="trendFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={SERIES} stopOpacity={0.18} />
                  <stop offset="100%" stopColor={SERIES} stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke={GRID} vertical={false} />
              <XAxis
                dataKey="period_start"
                tickFormatter={(value: string) => bucketLabel(value, trend.granularity)}
                axisLine={{ stroke: GRID }}
                tickLine={false}
                tick={{ fill: AXIS_TEXT, fontSize: 12 }}
                minTickGap={24}
              />
              <YAxis
                allowDecimals={false}
                axisLine={false}
                tickLine={false}
                width={64}
                tick={{ fill: AXIS_TEXT, fontSize: 12 }}
                tickFormatter={(value: number) => axisTick(value, money)}
              />
              <Tooltip content={<TrendTooltip granularity={trend.granularity} />} cursor={{ stroke: AXIS_TEXT, strokeWidth: 1 }} />
              <Area
                type="monotone"
                dataKey={metric}
                stroke={SERIES}
                strokeWidth={2}
                fill="url(#trendFill)"
                activeDot={{ r: 5, stroke: "#ffffff", strokeWidth: 2 }}
                isAnimationActive={false}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}
