"use client";

import { useMemo, useState } from "react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import type { ApiError } from "@/lib/api/client";
import type { Order } from "@/lib/api/types";
import { formatCurrency } from "@/lib/format";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

interface RevenueChartProps {
  orders: Order[] | undefined;
  loading: boolean;
  error: ApiError | null;
  onRetry: () => void;
}

function orderYear(order: Order): number | null {
  if (!order.order_date) return null;
  const date = new Date(order.order_date);
  return Number.isNaN(date.getTime()) ? null : date.getFullYear();
}

/**
 * Monthly value of non-cancelled orders, computed from the real order list.
 * Order values are not necessarily paid revenue: the backend has no payments
 * or revenue analytics endpoint yet.
 */
export default function RevenueChart({ orders, loading, error, onRetry }: RevenueChartProps) {
  const valid = useMemo(() => (orders ?? []).filter((o) => o.status !== "CANCELLED"), [orders]);
  const years = useMemo(() => {
    const set = new Set(valid.map(orderYear).filter((y): y is number => y !== null));
    return [...set].sort((a, b) => b - a);
  }, [valid]);
  const [selectedYear, setSelectedYear] = useState<number | null>(null);
  const year = selectedYear !== null && years.includes(selectedYear) ? selectedYear : (years[0] ?? null);

  const monthly = useMemo(() => {
    const totals = MONTHS.map((month) => ({ month, value: 0 }));
    for (const order of valid) {
      if (!order.order_date || orderYear(order) !== year) continue;
      totals[new Date(order.order_date).getMonth()].value += order.total_amount;
    }
    return totals.map((t) => ({ ...t, value: Math.round(t.value * 100) / 100 }));
  }, [valid, year]);

  return (
    <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm">
      <div className="flex items-center justify-between mb-6 gap-4">
        <div>
          <h3 className="text-lg font-bold text-slate-900">Order Value Overview</h3>
          <p className="text-sm text-slate-500 mt-1">Monthly value of non-cancelled orders</p>
        </div>

        {years.length > 0 && (
          <select
            value={year ?? ""}
            onChange={(e) => setSelectedYear(Number(e.target.value))}
            aria-label="Year"
            className="border border-slate-200 rounded-lg px-3 py-2 text-sm text-slate-600 outline-none"
          >
            {years.map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </select>
        )}
      </div>

      {loading && !orders ? (
        <LoadingState label="Loading orders..." />
      ) : error && !orders ? (
        <ErrorState error={error} onRetry={onRetry} />
      ) : years.length === 0 ? (
        <EmptyState title="No order data yet" description="The chart fills in as orders are created." />
      ) : (
        <div className="h-[300px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={monthly}>
              <defs>
                <linearGradient id="revenueGradient" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#2563eb" stopOpacity={0.25} />
                  <stop offset="95%" stopColor="#2563eb" stopOpacity={0} />
                </linearGradient>
              </defs>

              <CartesianGrid strokeDasharray="3 3" vertical={false} />

              <XAxis dataKey="month" axisLine={false} tickLine={false} tick={{ fill: "#94a3b8", fontSize: 12 }} />

              <YAxis
                axisLine={false}
                tickLine={false}
                tick={{ fill: "#94a3b8", fontSize: 12 }}
                tickFormatter={(value: number) => (value >= 1000 ? `$${value / 1000}k` : `$${value}`)}
              />

              <Tooltip formatter={(value) => [formatCurrency(Number(value)), "Order value"]} />

              <Area type="monotone" dataKey="value" stroke="#2563eb" strokeWidth={3} fill="url(#revenueGradient)" />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}
