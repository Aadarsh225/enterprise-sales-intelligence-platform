import { type LucideIcon, TrendingUp, TrendingDown } from "lucide-react";

interface StatCardProps {
  title: string;
  value: string;
  icon: LucideIcon;
  /** Period-over-period change; only shown when real comparison data exists. */
  change?: string;
  trend?: "up" | "down";
  /** Explanatory text shown when there is no change figure. */
  caption?: string;
  loading?: boolean;
  unavailable?: boolean;
}

export default function StatCard({ title, value, icon: Icon, change, trend, caption, loading, unavailable }: StatCardProps) {
  const isPositive = trend !== "down";

  return (
    <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm">
      <div className="flex items-center justify-between">
        <p className="text-sm font-medium text-slate-500">{title}</p>

        <div className="p-2 bg-blue-50 rounded-lg">
          <Icon size={20} className="text-blue-600" />
        </div>
      </div>

      {loading ? (
        <div className="h-8 w-28 mt-4 rounded bg-slate-100 animate-pulse" aria-label="Loading" />
      ) : (
        <h3 className={`text-2xl font-bold mt-4 ${unavailable ? "text-slate-400" : "text-slate-900"}`}>{value}</h3>
      )}

      <div className="flex items-center gap-2 mt-3 min-h-5">
        {change ? (
          <>
            {isPositive ? (
              <TrendingUp size={16} className="text-green-600" />
            ) : (
              <TrendingDown size={16} className="text-red-600" />
            )}
            <span className={`text-sm font-semibold ${isPositive ? "text-green-600" : "text-red-600"}`}>{change}</span>
            <span className="text-xs text-slate-400">vs. last month</span>
          </>
        ) : (
          caption && <span className="text-xs text-slate-400">{caption}</span>
        )}
      </div>
    </div>
  );
}
