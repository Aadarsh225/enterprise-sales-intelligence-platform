"use client";

import { useCallback, useState, type ReactNode } from "react";
import Link from "next/link";
import { Info } from "lucide-react";

import SessionGate from "@/components/auth/SessionGate";
import KpiCards from "@/components/analytics/KpiCards";
import PeriodPicker from "@/components/analytics/PeriodPicker";
import SalesTrendChart from "@/components/analytics/SalesTrendChart";
import { defaultGranularity, formatPeriod, presetPeriod, type Period, type PresetId } from "@/components/analytics/period";
import ListToolbar from "@/components/ui/ListToolbar";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { analyticsApi } from "@/lib/api/analytics";
import type { ApiError } from "@/lib/api/client";
import type { TrendGranularity } from "@/lib/api/types";
import { formatCurrency, formatNumber, ORDER_STATUS_LABELS, ORDER_STATUS_STYLES } from "@/lib/format";
import { type ApiData, useApiData } from "@/lib/hooks/useApiData";

const TOP_N = 5;

function Panel({ title, description, children, testId }: { title: string; description: string; children: ReactNode; testId?: string }) {
  return (
    <section className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden" data-testid={testId}>
      <div className="px-6 py-4 border-b border-slate-100">
        <h3 className="text-base font-semibold text-slate-900">{title}</h3>
        <p className="text-sm text-slate-500">{description}</p>
      </div>
      {children}
    </section>
  );
}

/** Loading, error and empty states for one panel's data. */
function Loaded<T>({ result, isEmpty, empty, children }: { result: ApiData<T>; isEmpty: (data: T) => boolean; empty: string; children: (data: T) => ReactNode }) {
  if (!result.data) {
    return result.error ? <ErrorState error={result.error as ApiError} onRetry={result.reload} /> : <LoadingState label="Loading..." />;
  }
  if (isEmpty(result.data)) return <EmptyState title="Nothing in this period" description={empty} />;
  return <>{children(result.data)}</>;
}

interface Column<T> {
  label: string;
  align?: "right";
  cell: (row: T) => ReactNode;
}

function Table<T>({ rows, columns, rowKey, testId }: { rows: T[]; columns: Column<T>[]; rowKey: (row: T) => string; testId: string }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left" data-testid={testId}>
        <thead className="bg-slate-50 text-xs uppercase text-slate-500">
          <tr>
            {columns.map((c) => (
              <th key={c.label} className={`px-6 py-3 ${c.align === "right" ? "text-right" : ""}`}>
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((row) => (
            <tr key={rowKey(row)}>
              {columns.map((c) => (
                <td key={c.label} className={`px-6 py-3 text-sm text-slate-700 ${c.align === "right" ? "text-right" : ""}`}>
                  {c.cell(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const share = (value: number) => `${value.toFixed(1)}%`;

function Analytics() {
  const [period, setPeriod] = useState<Period>(() => presetPeriod(30));
  const [preset, setPreset] = useState<PresetId | "custom">("30");
  const [granularityChoice, setGranularityChoice] = useState<TrendGranularity | null>(null);
  const granularity = granularityChoice ?? defaultGranularity(period);

  const summary = useApiData(useCallback((signal: AbortSignal) => analyticsApi.summary(period, signal), [period]));
  const trend = useApiData(useCallback((signal: AbortSignal) => analyticsApi.trend({ ...period, granularity }, signal), [period, granularity]));
  const status = useApiData(useCallback((signal: AbortSignal) => analyticsApi.status(period, signal), [period]));
  const products = useApiData(useCallback((signal: AbortSignal) => analyticsApi.topProducts({ ...period, limit: TOP_N }, signal), [period]));
  const customers = useApiData(useCallback((signal: AbortSignal) => analyticsApi.topCustomers({ ...period, limit: TOP_N }, signal), [period]));
  const categories = useApiData(useCallback((signal: AbortSignal) => analyticsApi.categories(period, signal), [period]));
  const salespeople = useApiData(useCallback((signal: AbortSignal) => analyticsApi.salespeople(period, signal), [period]));
  const all = [summary, trend, status, products, customers, categories, salespeople];

  const changePeriod = (next: Period, nextPreset: PresetId | "custom") => {
    setPeriod(next);
    setPreset(nextPreset);
    setGranularityChoice(null);
  };

  return (
    <div className="space-y-6">
      <ListToolbar
        title="Analytics"
        subtitle={`Sales from recorded orders, ${formatPeriod(period)} (UTC)`}
        onRefresh={() => all.forEach((r) => r.reload())}
        refreshing={all.some((r) => r.loading)}
      />

      <PeriodPicker value={period} preset={preset} onChange={changePeriod} />

      <div className="flex items-start gap-3 rounded-lg border border-blue-100 bg-blue-50 px-4 py-3 text-sm text-blue-800">
        <Info size={18} className="mt-0.5 shrink-0" />
        <p>
          Order value is the total of non-cancelled orders placed in the period; payments received counts completed payments. Each
          figure is compared with the same number of days just before the period. See{" "}
          <Link href="/analytics/segments" className="font-medium underline">
            customer segments
          </Link>{" "}
          for recency, frequency and spend scores.
        </p>
      </div>

      {summary.data ? (
        <KpiCards summary={summary.data} />
      ) : (
        <div className="bg-white rounded-xl border border-slate-200">
          {summary.error ? <ErrorState error={summary.error} onRetry={summary.reload} /> : <LoadingState label="Loading analytics..." />}
        </div>
      )}

      {trend.data ? (
        <SalesTrendChart
          trend={trend.data}
          granularity={granularity}
          onGranularity={setGranularityChoice}
          busy={trend.loading || trend.data.granularity !== granularity}
        />
      ) : (
        <div className="bg-white rounded-xl border border-slate-200">
          {trend.error ? <ErrorState error={trend.error} onRetry={trend.reload} /> : <LoadingState label="Loading trend..." />}
        </div>
      )}

      <Panel title="Orders by status" description="Every order placed in the period, including cancelled ones" testId="status-panel">
        <Loaded result={status} isEmpty={(d) => d.total_orders === 0} empty="No orders were placed in this period.">
          {(d) => (
            <Table
              testId="status-table"
              rows={d.statuses}
              rowKey={(r) => r.status}
              columns={[
                {
                  label: "Status",
                  cell: (r) => <span className={`px-3 py-1 rounded-full text-xs font-medium ${ORDER_STATUS_STYLES[r.status]}`}>{ORDER_STATUS_LABELS[r.status]}</span>,
                },
                { label: "Orders", align: "right", cell: (r) => formatNumber(r.orders) },
                { label: "Share", align: "right", cell: (r) => share(r.share_percent) },
                { label: "Order value", align: "right", cell: (r) => formatCurrency(r.order_value) },
              ]}
            />
          )}
        </Loaded>
      </Panel>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <Panel title="Top products" description={`The ${TOP_N} products with the highest order value`} testId="products-panel">
          <Loaded result={products} isEmpty={(d) => d.products.length === 0} empty="No product was ordered in this period.">
            {(d) => (
              <Table
                testId="products-table"
                rows={d.products}
                rowKey={(r) => r.product_id}
                columns={[
                  { label: "Product", cell: (r) => <span className="font-medium text-slate-800">{`${r.name} (${r.product_code})`}</span> },
                  { label: "Units", align: "right", cell: (r) => formatNumber(r.units) },
                  { label: "Order value", align: "right", cell: (r) => formatCurrency(r.order_value) },
                ]}
              />
            )}
          </Loaded>
        </Panel>
        <Panel title="Top customers" description={`The ${TOP_N} customers with the highest order value`} testId="customers-panel">
          <Loaded result={customers} isEmpty={(d) => d.customers.length === 0} empty="No customer ordered in this period.">
            {(d) => (
              <Table
                testId="customers-table"
                rows={d.customers}
                rowKey={(r) => r.customer_id}
                columns={[
                  { label: "Customer", cell: (r) => <span className="font-medium text-slate-800">{`${r.name} (${r.customer_code})`}</span> },
                  { label: "Orders", align: "right", cell: (r) => formatNumber(r.orders) },
                  { label: "Order value", align: "right", cell: (r) => formatCurrency(r.order_value) },
                ]}
              />
            )}
          </Loaded>
        </Panel>
        <Panel title="Sales by category" description="Order lines grouped by the product's category" testId="categories-panel">
          <Loaded result={categories} isEmpty={(d) => d.categories.length === 0} empty="No product was ordered in this period.">
            {(d) => (
              <Table
                testId="categories-table"
                rows={d.categories}
                rowKey={(r) => r.category_id ?? "none"}
                columns={[
                  { label: "Category", cell: (r) => <span className="font-medium text-slate-800">{r.name}</span> },
                  { label: "Units", align: "right", cell: (r) => formatNumber(r.units) },
                  { label: "Share", align: "right", cell: (r) => share(r.share_percent) },
                  { label: "Order value", align: "right", cell: (r) => formatCurrency(r.order_value) },
                ]}
              />
            )}
          </Loaded>
        </Panel>
        <Panel title="Sales by salesperson" description="Orders credited to each employee" testId="salespeople-panel">
          <Loaded result={salespeople} isEmpty={(d) => d.salespeople.length === 0} empty="No orders were placed in this period.">
            {(d) => (
              <Table
                testId="salespeople-table"
                rows={d.salespeople}
                rowKey={(r) => r.employee_id ?? "none"}
                columns={[
                  { label: "Salesperson", cell: (r) => <span className="font-medium text-slate-800">{r.name}</span> },
                  { label: "Orders", align: "right", cell: (r) => formatNumber(r.orders) },
                  { label: "Share", align: "right", cell: (r) => share(r.share_percent) },
                  { label: "Order value", align: "right", cell: (r) => formatCurrency(r.order_value) },
                ]}
              />
            )}
          </Loaded>
        </Panel>
      </div>
    </div>
  );
}

export default function AnalyticsPage() {
  return (
    <SessionGate>
      <Analytics />
    </SessionGate>
  );
}
