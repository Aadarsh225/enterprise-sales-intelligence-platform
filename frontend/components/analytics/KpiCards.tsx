import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";

import type { SalesSummary, SalesTotals } from "@/lib/api/types";
import { formatCurrency, formatNumber } from "@/lib/format";

interface Kpi {
  key: keyof SalesTotals;
  label: string;
  money?: boolean;
  /** For measures where an increase is bad news. */
  lowerIsBetter?: boolean;
  hint: string;
}

const KPIS: Kpi[] = [
  { key: "order_value", label: "Order value", money: true, hint: "Total of non-cancelled orders" },
  { key: "orders", label: "Orders", hint: "Non-cancelled orders placed" },
  { key: "average_order_value", label: "Average order", money: true, hint: "Order value ÷ orders" },
  { key: "customers", label: "Ordering customers", hint: "Customers with at least one order" },
  { key: "units", label: "Units ordered", hint: "Quantity across order lines" },
  { key: "payments_received", label: "Payments received", money: true, hint: "Completed payments in the period" },
  { key: "cancelled_orders", label: "Cancelled orders", lowerIsBetter: true, hint: "Orders placed then cancelled" },
];

function Change({ value, lowerIsBetter, days }: { value: number | null; lowerIsBetter?: boolean; days: number }) {
  const compared = `vs previous ${days} day${days === 1 ? "" : "s"}`;
  if (value === null) return <p className="text-xs text-slate-500">No data in the previous {days} days</p>;
  const rounded = Math.round(value * 10) / 10;
  if (rounded === 0) {
    return (
      <p className="text-xs text-slate-500 flex items-center gap-1">
        <Minus size={14} aria-hidden /> No change {compared}
      </p>
    );
  }
  const good = lowerIsBetter ? rounded < 0 : rounded > 0;
  const Icon = rounded > 0 ? ArrowUpRight : ArrowDownRight;
  return (
    <p className={`text-xs flex items-center gap-1 ${good ? "text-emerald-700" : "text-red-700"}`}>
      <Icon size={14} aria-hidden />
      <span className="font-semibold">
        {rounded > 0 ? "+" : ""}
        {rounded.toFixed(1)}%
      </span>
      <span className="text-slate-500">{compared}</span>
    </p>
  );
}

/** Headline figures for the period, each compared with the period just before it. */
export default function KpiCards({ summary }: { summary: SalesSummary }) {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4" data-testid="kpi-cards">
      {KPIS.map((kpi) => {
        const value = summary.current[kpi.key];
        return (
          <div key={kpi.key} className="bg-white rounded-xl border border-slate-200 shadow-sm p-5 space-y-2" data-testid={`kpi-${kpi.key}`}>
            <p className="text-sm font-medium text-slate-500" title={kpi.hint}>
              {kpi.label}
            </p>
            <p className="text-2xl font-bold text-slate-900" data-testid="kpi-value">
              {kpi.money ? formatCurrency(value) : formatNumber(value)}
            </p>
            <Change value={summary.change_percent[kpi.key]} lowerIsBetter={kpi.lowerIsBetter} days={summary.previous_period.days} />
          </div>
        );
      })}
    </div>
  );
}
