"use client";

import { useCallback, useMemo, useState } from "react";
import { Area, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { bucketLabel } from "@/components/analytics/period";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { insightsApi } from "@/lib/api/insights";
import type { ForecastMetric, SalesForecast, TrendGranularity } from "@/lib/api/types";
import { formatCurrency, formatNumber } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";

const SERIES = "#2563eb";
const GRID = "#e2e8f0";
const AXIS_TEXT = "#64748b";
const UNITS: Record<TrendGranularity, string> = { day: "days", week: "weeks", month: "months" };

interface Row {
  period_start: string;
  actual?: number;
  forecast?: number;
  range?: [number, number];
}

function chartRows(data: SalesForecast): Row[] {
  const rows: Row[] = data.history.map((h) => ({ period_start: h.period_start, actual: h.value }));
  const last = rows.at(-1);
  if (last && data.forecast.length) {
    // Join the forecast line to the last recorded value.
    last.forecast = last.actual;
    last.range = [last.actual!, last.actual!];
  }
  for (const f of data.forecast) rows.push({ period_start: f.period_start, forecast: f.value, range: [f.lower, f.upper] });
  return rows;
}

function ForecastTooltip({ active, payload, data }: { active?: boolean; payload?: { payload: Row }[]; data: SalesForecast }) {
  if (!active || !payload?.length) return null;
  const row = payload[0].payload;
  const format = (v: number) => (data.metric === "order_value" ? formatCurrency(v) : formatNumber(v));
  const isForecast = row.actual === undefined;
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 shadow-md text-sm">
      <p className="font-medium text-slate-900">{bucketLabel(row.period_start, data.granularity, true)}</p>
      {isForecast ? (
        <>
          <p className="text-slate-600">Forecast: {format(row.forecast!)}</p>
          <p className="text-slate-500">
            {data.interval_percent}% range: {format(row.range![0])} – {format(row.range![1])}
          </p>
        </>
      ) : (
        <p className="text-slate-600">Recorded: {format(row.actual!)}</p>
      )}
    </div>
  );
}

function Legend({ interval }: { interval: number }) {
  return (
    <div className="flex flex-wrap items-center gap-4 text-xs text-slate-600" data-testid="forecast-legend">
      <span className="flex items-center gap-2">
        <svg width="24" height="8" aria-hidden>
          <line x1="0" y1="4" x2="24" y2="4" stroke={SERIES} strokeWidth="2" />
        </svg>
        Recorded
      </span>
      <span className="flex items-center gap-2">
        <svg width="24" height="8" aria-hidden>
          <line x1="0" y1="4" x2="24" y2="4" stroke={SERIES} strokeWidth="2" strokeDasharray="6 4" />
        </svg>
        Forecast
      </span>
      <span className="flex items-center gap-2">
        <span className="inline-block h-3 w-6 rounded-sm" style={{ background: SERIES, opacity: 0.15 }} aria-hidden />
        {interval}% range
      </span>
    </div>
  );
}

/** Forecast of order value or order count from complete past periods. */
export default function ForecastPanel() {
  const [granularity, setGranularity] = useState<TrendGranularity>("week");
  const [metric, setMetric] = useState<ForecastMetric>("order_value");
  const [showTable, setShowTable] = useState(false);
  const result = useApiData(useCallback((signal: AbortSignal) => insightsApi.forecast({ granularity, metric }, signal), [granularity, metric]));
  const data = result.data;
  const rows = useMemo(() => (data ? chartRows(data) : []), [data]);
  const money = metric === "order_value";
  const format = (v: number) => (money ? formatCurrency(v) : formatNumber(v));
  const busy = result.loading || (data !== undefined && (data.granularity !== granularity || data.metric !== metric));

  return (
    <section className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4" data-testid="forecast-panel" aria-busy={busy}>
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-slate-900">Sales forecast</h3>
          <p className="text-sm text-slate-500">Based on complete past periods of non-cancelled orders (UTC)</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={metric}
            onChange={(e) => setMetric(e.target.value as ForecastMetric)}
            aria-label="Forecast measure"
            className="border border-slate-200 rounded-lg px-3 py-1.5 text-sm text-slate-600"
          >
            <option value="order_value">Order value</option>
            <option value="orders">Orders</option>
          </select>
          <select
            value={granularity}
            onChange={(e) => setGranularity(e.target.value as TrendGranularity)}
            aria-label="Forecast period"
            className="border border-slate-200 rounded-lg px-3 py-1.5 text-sm text-slate-600"
          >
            <option value="day">Daily</option>
            <option value="week">Weekly</option>
            <option value="month">Monthly</option>
          </select>
          {data?.available && (
            <button
              type="button"
              onClick={() => setShowTable((v) => !v)}
              aria-pressed={showTable}
              className="px-3 py-1.5 rounded-lg border border-slate-200 text-sm text-slate-600 hover:bg-slate-50"
            >
              {showTable ? "Show chart" : "Show table"}
            </button>
          )}
        </div>
      </div>

      {!data ? (
        result.error ? <ErrorState error={result.error} onRetry={result.reload} /> : <LoadingState label="Fitting the forecast..." />
      ) : !data.available ? (
        <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-6 text-sm text-slate-600" data-testid="forecast-unavailable">
          <p className="font-medium text-slate-800">No forecast yet</p>
          <p>{data.reason}</p>
        </div>
      ) : (
        <>
          <Legend interval={data.interval_percent} />
          {showTable ? (
            <div className="overflow-x-auto max-h-80">
              <table className="w-full text-left" data-testid="forecast-table">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500 sticky top-0">
                  <tr>
                    <th className="px-4 py-2">Period</th>
                    <th className="px-4 py-2 text-right">Forecast</th>
                    <th className="px-4 py-2 text-right">Low</th>
                    <th className="px-4 py-2 text-right">High</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.forecast.map((f) => (
                    <tr key={f.period_start}>
                      <td className="px-4 py-2 text-sm text-slate-700">{bucketLabel(f.period_start, data.granularity, true)}</td>
                      <td className="px-4 py-2 text-sm text-slate-900 text-right">{format(f.value)}</td>
                      <td className="px-4 py-2 text-sm text-slate-600 text-right">{format(f.lower)}</td>
                      <td className="px-4 py-2 text-sm text-slate-600 text-right">{format(f.upper)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="h-[300px] w-full" data-testid="forecast-chart" role="img" aria-label={`Recorded and forecast ${money ? "order value" : "orders"} per ${data.granularity}`}>
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                  <CartesianGrid stroke={GRID} vertical={false} />
                  <XAxis
                    dataKey="period_start"
                    tickFormatter={(v: string) => bucketLabel(v, data.granularity)}
                    axisLine={{ stroke: GRID }}
                    tickLine={false}
                    tick={{ fill: AXIS_TEXT, fontSize: 12 }}
                    minTickGap={24}
                  />
                  <YAxis
                    axisLine={false}
                    tickLine={false}
                    width={64}
                    tick={{ fill: AXIS_TEXT, fontSize: 12 }}
                    tickFormatter={(v: number) =>
                      `${money ? "$" : ""}${new Intl.NumberFormat("en-US", Math.abs(v) >= 10_000 ? { notation: "compact", maximumFractionDigits: 1 } : { maximumFractionDigits: 0 }).format(v)}`
                    }
                  />
                  <Tooltip content={<ForecastTooltip data={data} />} cursor={{ stroke: AXIS_TEXT, strokeWidth: 1 }} />
                  <Area dataKey="range" stroke="none" fill={SERIES} fillOpacity={0.15} isAnimationActive={false} connectNulls={false} />
                  <Line dataKey="actual" stroke={SERIES} strokeWidth={2} dot={false} activeDot={{ r: 5, stroke: "#ffffff", strokeWidth: 2 }} isAnimationActive={false} />
                  <Line
                    dataKey="forecast"
                    stroke={SERIES}
                    strokeWidth={2}
                    strokeDasharray="6 4"
                    dot={false}
                    activeDot={{ r: 5, stroke: "#ffffff", strokeWidth: 2 }}
                    isAnimationActive={false}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          )}
          <p className="text-xs text-slate-500" data-testid="forecast-method">
            {data.method}, fitted on {formatNumber(data.history.length)} {UNITS[data.granularity]}.
            {data.backtest &&
              ` Backtest on the last ${data.backtest.periods} ${UNITS[data.granularity]}: average error ${format(data.backtest.mae)}, against ${format(
                data.backtest.naive_mae,
              )} for repeating the last value${data.backtest.beats_naive ? "" : " — the model did not beat that simple guess, so treat the forecast with care"}.`}
          </p>
        </>
      )}
    </section>
  );
}
