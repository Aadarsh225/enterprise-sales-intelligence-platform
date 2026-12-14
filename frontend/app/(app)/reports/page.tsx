"use client";

import { useCallback, useMemo, useState } from "react";
import { Download, Printer } from "lucide-react";

import SessionGate from "@/components/auth/SessionGate";
import PeriodPicker from "@/components/analytics/PeriodPicker";
import { formatPeriod, presetPeriod, todayUtc, type Period, type PresetId } from "@/components/analytics/period";
import ListToolbar from "@/components/ui/ListToolbar";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { Button } from "@/components/ui/form";
import { analyticsApi } from "@/lib/api/analytics";
import type { CohortReport, RegionLevel } from "@/lib/api/types";
import { downloadCsv, toCsv, type Cell, type ReportColumn } from "@/lib/csv";
import { formatCurrency, formatNumber } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";

type ReportId = "regions" | "cohorts" | "turnover" | "products" | "customers" | "categories" | "salespeople";

const REPORTS: { id: ReportId; label: string; description: string }[] = [
  { id: "regions", label: "Sales by region", description: "Order value by the customer's country, state or city." },
  { id: "cohorts", label: "Customer cohorts", description: "Customers grouped by the month of their first order, and how many ordered again in each later month." },
  { id: "turnover", label: "Inventory turnover", description: "How fast each product's stock sells, from the stock ledger." },
  { id: "products", label: "Sales by product", description: "Units and order value per product." },
  { id: "customers", label: "Sales by customer", description: "Orders and order value per customer." },
  { id: "categories", label: "Sales by category", description: "Units and order value per product category." },
  { id: "salespeople", label: "Sales by salesperson", description: "Orders and order value credited to each salesperson." },
];

/** The product and customer reports list at most this many rows, highest order value first. */
const RANK_LIMIT = 100;

interface ReportColumnSpec extends ReportColumn {
  format?: (value: Cell) => string;
  /** Percentages shaded on a single-hue scale (cohort retention). */
  heat?: boolean;
}

interface Table {
  /** The selection this table was built for (see `selection` below). */
  selection?: string;
  columns: ReportColumnSpec[];
  rows: Record<string, Cell>[];
  note?: string;
}

const money = (v: Cell) => (typeof v === "number" ? formatCurrency(v) : "—");
const count = (v: Cell) => (typeof v === "number" ? formatNumber(v) : "—");
const percent = (v: Cell) => (typeof v === "number" ? `${v.toFixed(1)}%` : "—");
const decimal = (v: Cell) => (typeof v === "number" ? v.toFixed(2) : "—");
const days = (v: Cell) => (typeof v === "number" ? formatNumber(Math.round(v)) : "—");
const selectClass = "rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700";

function thisMonth(): string {
  return todayUtc().slice(0, 7);
}

/** Single-hue (blue) steps, light to dark; text switches to white on the dark steps. */
function heatClass(value: Cell): string {
  if (typeof value !== "number") return "text-slate-400";
  if (value >= 80) return "bg-blue-700 text-white";
  if (value >= 60) return "bg-blue-500 text-white";
  if (value >= 40) return "bg-blue-300 text-slate-900";
  if (value >= 20) return "bg-blue-100 text-slate-900";
  if (value > 0) return "bg-blue-50 text-slate-900";
  return "text-slate-500";
}

function cohortTable(data: CohortReport): Table {
  const width = data.cohorts.length;
  const columns: ReportColumnSpec[] = [
    { key: "cohort", label: "Cohort" },
    { key: "customers", label: "New customers", align: "right", format: count },
    ...Array.from({ length: width }, (_, i) => ({ key: `m${i}`, label: `Month ${i}`, align: "right" as const, format: percent, heat: true })),
  ];
  const rows = data.cohorts.map((c) => {
    const row: Record<string, Cell> = { cohort: c.cohort, customers: c.customers };
    for (const m of c.months) row[`m${m.offset}`] = m.retention_percent;
    return row;
  });
  const average: Record<string, Cell> = { cohort: "Average", customers: data.new_customers };
  for (const a of data.average) average[`m${a.offset}`] = a.retention_percent;
  return {
    columns,
    rows: data.new_customers ? [...rows, average] : rows,
    note: "Month 0 is the month of the first order, so it is always 100%. Later months show the share of the cohort that ordered again that month. The average weights each cohort by its size.",
  };
}

function Reports() {
  const [reportId, setReportId] = useState<ReportId>("regions");
  const [period, setPeriod] = useState<Period>(() => presetPeriod(90));
  const [preset, setPreset] = useState<PresetId | "custom">("90");
  const [level, setLevel] = useState<RegionLevel>("country");
  const [months, setMonths] = useState(12);
  const [monthTo, setMonthTo] = useState(thisMonth);
  const [sort, setSort] = useState<"fastest" | "slowest">("slowest");
  const report = REPORTS.find((r) => r.id === reportId)!;
  const usesPeriod = reportId !== "cohorts";

  // Identifies what is selected, so a table loaded for an earlier selection is
  // never shown under the current title while the new one loads.
  const selection = JSON.stringify([reportId, period, level, months, monthTo, sort]);
  const build = useCallback(
    async (signal: AbortSignal): Promise<Table> => {
      switch (reportId) {
        case "regions": {
          const data = await analyticsApi.regions({ ...period, level }, signal);
          const place: ReportColumnSpec[] = [
            { key: "country", label: "Country" },
            ...(level !== "country" ? [{ key: "state", label: "State / province" }] : []),
            ...(level === "city" ? [{ key: "city", label: "City" }] : []),
          ];
          return {
            columns: [
              ...place,
              { key: "orders", label: "Orders", align: "right", format: count },
              { key: "customers", label: "Customers", align: "right", format: count },
              { key: "order_value", label: "Order value", align: "right", format: money },
              { key: "share_percent", label: "Share", align: "right", format: percent },
            ],
            rows: data.regions.map((r) => ({ ...r, state: r.state ?? null, city: r.city ?? null })),
            note: "A customer's region comes from their address book: the default shipping address first. Customers without an address are listed as Unknown.",
          };
        }
        case "cohorts":
          return cohortTable(await analyticsApi.cohorts({ months, month_to: monthTo }, signal));
        case "turnover": {
          const data = await analyticsApi.inventoryTurnover({ ...period, sort }, signal);
          const s = data.summary;
          return {
            columns: [
              { key: "product_code", label: "Code" },
              { key: "name", label: "Product" },
              { key: "opening_stock", label: "Opening stock", align: "right", format: count },
              { key: "closing_stock", label: "Closing stock", align: "right", format: count },
              { key: "average_stock", label: "Average stock", align: "right", format: decimal },
              { key: "units_sold", label: "Units sold", align: "right", format: count },
              { key: "turnover", label: "Turnover", align: "right", format: decimal },
              { key: "days_of_inventory", label: "Days of stock", align: "right", format: days },
              { key: "cost_of_units_sold", label: "Cost of units sold", align: "right", format: money },
            ],
            rows: data.products.map((p) => ({ ...p, is_active: p.is_active ? "yes" : "no" })),
            note:
              `Overall turnover ${s.turnover === null ? "—" : s.turnover.toFixed(2)}` +
              (s.days_of_inventory === null ? "" : `, about ${Math.round(s.days_of_inventory)} days of stock`) +
              `. ${s.not_selling} of ${s.products} products sold nothing in the period. Turnover is units sold ÷ average stock; values use today's cost price.`,
          };
        }
        case "products": {
          const data = await analyticsApi.topProducts({ ...period, limit: RANK_LIMIT }, signal);
          return {
            columns: [
              { key: "product_code", label: "Code" },
              { key: "name", label: "Product" },
              { key: "units", label: "Units", align: "right", format: count },
              { key: "orders", label: "Orders", align: "right", format: count },
              { key: "order_value", label: "Order value", align: "right", format: money },
            ],
            rows: data.products.map((p) => ({ ...p })),
            note: `Up to ${RANK_LIMIT} products, highest order value first.`,
          };
        }
        case "customers": {
          const data = await analyticsApi.topCustomers({ ...period, limit: RANK_LIMIT }, signal);
          return {
            columns: [
              { key: "customer_code", label: "Code" },
              { key: "name", label: "Customer" },
              { key: "orders", label: "Orders", align: "right", format: count },
              { key: "order_value", label: "Order value", align: "right", format: money },
              { key: "last_order_date", label: "Last order (UTC)" },
            ],
            rows: data.customers.map((c) => ({ ...c, last_order_date: c.last_order_date ? c.last_order_date.slice(0, 10) : null })),
            note: `Up to ${RANK_LIMIT} customers, highest order value first.`,
          };
        }
        case "categories": {
          const data = await analyticsApi.categories(period, signal);
          return {
            columns: [
              { key: "name", label: "Category" },
              { key: "units", label: "Units", align: "right", format: count },
              { key: "order_value", label: "Order value", align: "right", format: money },
              { key: "share_percent", label: "Share", align: "right", format: percent },
            ],
            rows: data.categories.map((c) => ({ ...c })),
          };
        }
        case "salespeople": {
          const data = await analyticsApi.salespeople(period, signal);
          return {
            columns: [
              { key: "employee_code", label: "Code" },
              { key: "name", label: "Salesperson" },
              { key: "orders", label: "Orders", align: "right", format: count },
              { key: "order_value", label: "Order value", align: "right", format: money },
              { key: "share_percent", label: "Share", align: "right", format: percent },
            ],
            rows: data.salespeople.map((p) => ({ ...p })),
          };
        }
      }
    },
    [reportId, period, level, months, monthTo, sort],
  );
  const loader = useCallback(
    async (signal: AbortSignal): Promise<Table> => ({ ...(await build(signal)), selection }),
    [build, selection],
  );
  const result = useApiData(loader);
  const current = result.data?.selection === selection ? result.data : undefined;
  const table = { ...result, data: current };

  const scope = usesPeriod ? `${formatPeriod(period)} (UTC)` : `${months} cohorts to ${monthTo} (UTC)`;
  const fileName = useMemo(
    () => `nexasales-${reportId}-${usesPeriod ? `${period.date_from}-to-${period.date_to}` : `${months}m-to-${monthTo}`}.csv`,
    [reportId, usesPeriod, period, months, monthTo],
  );

  return (
    <div className="space-y-6">
      <ListToolbar
        title="Reports"
        subtitle="Tables built from recorded orders and stock movements, ready to download or print"
        onRefresh={table.reload}
        refreshing={table.loading}
        actions={
          <div className="flex gap-2 print:hidden">
            <Button
              variant="secondary"
              disabled={!table.data || table.data.rows.length === 0}
              onClick={() => table.data && downloadCsv(fileName, toCsv(table.data.columns, table.data.rows))}
            >
              <Download size={16} /> Download CSV
            </Button>
            <Button variant="secondary" disabled={!table.data} onClick={() => window.print()}>
              <Printer size={16} /> Print
            </Button>
          </div>
        }
      />

      <div className="flex flex-wrap items-center gap-3 print:hidden">
        <select aria-label="Report" className={selectClass} value={reportId} onChange={(e) => setReportId(e.target.value as ReportId)}>
          {REPORTS.map((r) => (
            <option key={r.id} value={r.id}>
              {r.label}
            </option>
          ))}
        </select>
        {reportId === "regions" && (
          <select aria-label="Group by" className={selectClass} value={level} onChange={(e) => setLevel(e.target.value as RegionLevel)}>
            <option value="country">By country</option>
            <option value="state">By state / province</option>
            <option value="city">By city</option>
          </select>
        )}
        {reportId === "turnover" && (
          <select aria-label="Order" className={selectClass} value={sort} onChange={(e) => setSort(e.target.value as "fastest" | "slowest")}>
            <option value="slowest">Slowest moving first</option>
            <option value="fastest">Fastest moving first</option>
          </select>
        )}
        {reportId === "cohorts" && (
          <>
            <select aria-label="Number of cohorts" className={selectClass} value={months} onChange={(e) => setMonths(Number(e.target.value))}>
              {[6, 12, 24].map((n) => (
                <option key={n} value={n}>
                  {n} months
                </option>
              ))}
            </select>
            <label className="flex items-center gap-2 text-sm text-slate-600">
              Up to
              <input
                type="month"
                aria-label="Last month"
                className={selectClass}
                value={monthTo}
                max={thisMonth()}
                onChange={(e) => e.target.value && setMonthTo(e.target.value)}
              />
            </label>
          </>
        )}
      </div>
      {usesPeriod && (
        <div className="print:hidden">
          <PeriodPicker
            value={period}
            preset={preset}
            onChange={(next, nextPreset) => {
              setPeriod(next);
              setPreset(nextPreset);
            }}
          />
        </div>
      )}

      <section
        className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden"
        data-testid="report"
        data-state={table.data ? "ready" : table.error ? "error" : "loading"}
      >
        <div className="px-6 py-4 border-b border-slate-100">
          <h3 className="text-base font-semibold text-slate-900" data-testid="report-title">
            {report.label}
          </h3>
          <p className="text-sm text-slate-500">
            {report.description} {scope}.
          </p>
        </div>
        {!table.data ? (
          table.error ? <ErrorState error={table.error} onRetry={table.reload} /> : <LoadingState label="Building report..." />
        ) : table.data.rows.length === 0 ? (
          <EmptyState title="Nothing to report" description="There is no recorded activity for this selection." />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm" data-testid="report-table">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                  <tr>
                    {table.data.columns.map((c) => (
                      <th key={c.key} scope="col" className={`px-4 py-3 whitespace-nowrap ${c.align === "right" ? "text-right" : ""}`}>
                        {c.label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {table.data.rows.map((row, index) => (
                    <tr key={index} data-testid="report-row" className={row.cohort === "Average" ? "font-semibold" : undefined}>
                      {table.data!.columns.map((c) => {
                        const value = row[c.key] ?? null;
                        const text = c.format ? c.format(value) : value === null ? "—" : String(value);
                        return (
                          <td
                            key={c.key}
                            className={`px-4 py-2.5 whitespace-nowrap ${c.align === "right" ? "text-right tabular-nums" : ""} ${
                              c.heat ? heatClass(value) : "text-slate-700"
                            }`}
                          >
                            {text}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {table.data.note && <p className="px-6 py-4 text-xs text-slate-500 border-t border-slate-100" data-testid="report-note">{table.data.note}</p>}
          </>
        )}
      </section>
    </div>
  );
}

export default function ReportsPage() {
  return (
    <SessionGate>
      <Reports />
    </SessionGate>
  );
}
