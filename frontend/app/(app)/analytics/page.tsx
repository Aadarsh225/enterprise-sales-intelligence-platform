"use client";

import { useMemo, type ReactNode } from "react";
import { Info } from "lucide-react";

import SessionGate from "@/components/auth/SessionGate";
import ListToolbar from "@/components/ui/ListToolbar";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { customersApi } from "@/lib/api/customers";
import { ordersApi } from "@/lib/api/orders";
import { productsApi } from "@/lib/api/products";
import type { OrderStatus } from "@/lib/api/types";
import { customerName, formatCurrency, formatNumber, ORDER_STATUS_LABELS, ORDER_STATUS_STYLES } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";

const STATUSES = Object.keys(ORDER_STATUS_LABELS) as OrderStatus[];
const TOP_N = 5;

interface Ranked {
  id: string;
  label: string;
  value: number;
  detail: string;
}

function Panel({ title, description, children }: { title: string; description: string; children: ReactNode }) {
  return (
    <section className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
      <div className="px-6 py-4 border-b border-slate-100">
        <h3 className="text-base font-semibold text-slate-900">{title}</h3>
        <p className="text-sm text-slate-500">{description}</p>
      </div>
      {children}
    </section>
  );
}

function RankedTable({ rows, valueLabel, detailLabel, empty }: { rows: Ranked[]; valueLabel: string; detailLabel: string; empty: string }) {
  if (rows.length === 0) return <EmptyState title="No data yet" description={empty} />;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left">
        <thead className="bg-slate-50 text-xs uppercase text-slate-500">
          <tr>
            <th className="px-6 py-3">#</th>
            <th className="px-6 py-3">Name</th>
            <th className="px-6 py-3 text-right">{detailLabel}</th>
            <th className="px-6 py-3 text-right">{valueLabel}</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((row, index) => (
            <tr key={row.id}>
              <td className="px-6 py-3 text-sm text-slate-500">{index + 1}</td>
              <td className="px-6 py-3 text-sm font-medium text-slate-800">{row.label}</td>
              <td className="px-6 py-3 text-sm text-slate-600 text-right">{row.detail}</td>
              <td className="px-6 py-3 text-sm font-semibold text-slate-900 text-right">{formatCurrency(row.value)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Breakdowns computed only from the orders, customers and products the API returns. */
function Analytics() {
  const orders = useApiData(ordersApi.list);
  const customers = useApiData(customersApi.list);
  const products = useApiData(productsApi.list);

  const stats = useMemo(() => {
    if (!orders.data) return null;
    const byStatus = new Map<OrderStatus, { count: number; value: number }>(STATUSES.map((s) => [s, { count: 0, value: 0 }]));
    const byProduct = new Map<string, { value: number; quantity: number }>();
    const byCustomer = new Map<string, { value: number; orders: number }>();

    for (const order of orders.data) {
      const status = byStatus.get(order.status);
      if (status) {
        status.count += 1;
        status.value += order.total_amount;
      }
      if (order.status === "CANCELLED") continue; // consistent with the dashboard's order value
      const customer = byCustomer.get(order.customer_id) ?? { value: 0, orders: 0 };
      customer.value += order.total_amount;
      customer.orders += 1;
      byCustomer.set(order.customer_id, customer);
      for (const item of order.items) {
        const product = byProduct.get(item.product_id) ?? { value: 0, quantity: 0 };
        product.value += item.subtotal;
        product.quantity += item.quantity;
        byProduct.set(item.product_id, product);
      }
    }
    return { byStatus, byProduct, byCustomer, total: orders.data.length };
  }, [orders.data]);

  const topProducts: Ranked[] = useMemo(() => {
    if (!stats) return [];
    const names = new Map((products.data ?? []).map((p) => [p.id, `${p.name} (${p.product_code})`]));
    return [...stats.byProduct.entries()]
      .map(([id, s]) => ({ id, label: names.get(id) ?? (products.data ? "Unknown product" : "Loading..."), value: s.value, detail: formatNumber(s.quantity) }))
      .sort((a, b) => b.value - a.value)
      .slice(0, TOP_N);
  }, [stats, products.data]);

  const topCustomers: Ranked[] = useMemo(() => {
    if (!stats) return [];
    const names = new Map((customers.data ?? []).map((c) => [c.id, `${customerName(c)} (${c.customer_code})`]));
    return [...stats.byCustomer.entries()]
      .map(([id, s]) => ({ id, label: names.get(id) ?? (customers.data ? "Unknown customer" : "Loading..."), value: s.value, detail: formatNumber(s.orders) }))
      .sort((a, b) => b.value - a.value)
      .slice(0, TOP_N);
  }, [stats, customers.data]);

  const reload = () => {
    orders.reload();
    customers.reload();
    products.reload();
  };

  return (
    <div className="space-y-6">
      <ListToolbar title="Analytics" subtitle="Breakdowns of the orders recorded in NexaSales" onRefresh={reload} refreshing={orders.loading || customers.loading || products.loading} />

      <div className="flex items-start gap-3 rounded-lg border border-blue-100 bg-blue-50 px-4 py-3 text-sm text-blue-800">
        <Info size={18} className="mt-0.5 shrink-0" />
        <p>
          Figures are calculated from current order records. Cancelled orders are excluded from product and customer totals. Trends,
          growth rates and forecasts need historical reporting that the API does not provide yet, so they are not shown.
        </p>
      </div>

      {orders.loading && !orders.data ? (
        <div className="bg-white rounded-xl border border-slate-200">
          <LoadingState label="Loading analytics..." />
        </div>
      ) : orders.error && !orders.data ? (
        <div className="bg-white rounded-xl border border-slate-200">
          <ErrorState error={orders.error} onRetry={reload} />
        </div>
      ) : stats && stats.total === 0 ? (
        <div className="bg-white rounded-xl border border-slate-200">
          <EmptyState title="No orders yet" description="Analytics appear once orders have been recorded." />
        </div>
      ) : stats ? (
        <>
          <Panel title="Orders by status" description={`${formatNumber(stats.total)} order${stats.total === 1 ? "" : "s"} in total`}>
            <div className="overflow-x-auto">
              <table className="w-full text-left" data-testid="status-table">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                  <tr>
                    <th className="px-6 py-3">Status</th>
                    <th className="px-6 py-3 text-right">Orders</th>
                    <th className="px-6 py-3 text-right">Share</th>
                    <th className="px-6 py-3 text-right">Order value</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {STATUSES.map((status) => {
                    const s = stats.byStatus.get(status)!;
                    return (
                      <tr key={status}>
                        <td className="px-6 py-3">
                          <span className={`px-3 py-1 rounded-full text-xs font-medium ${ORDER_STATUS_STYLES[status]}`}>{ORDER_STATUS_LABELS[status]}</span>
                        </td>
                        <td className="px-6 py-3 text-sm text-slate-800 text-right">{formatNumber(s.count)}</td>
                        <td className="px-6 py-3 text-sm text-slate-600 text-right">{((s.count / stats.total) * 100).toFixed(1)}%</td>
                        <td className="px-6 py-3 text-sm text-slate-900 text-right">{formatCurrency(s.value)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Panel>

          <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
            <Panel title="Top products" description="By order value, excluding cancelled orders">
              <RankedTable rows={topProducts} valueLabel="Order value" detailLabel="Units" empty="No product has been ordered yet." />
            </Panel>
            <Panel title="Top customers" description="By order value, excluding cancelled orders">
              <RankedTable rows={topCustomers} valueLabel="Order value" detailLabel="Orders" empty="No customer has an active order yet." />
            </Panel>
          </div>
        </>
      ) : null}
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
