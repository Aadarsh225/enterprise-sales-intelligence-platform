"use client";

import { useCallback } from "react";
import Link from "next/link";

import { ErrorState, LoadingState } from "@/components/ui/States";
import { customersApi } from "@/lib/api/customers";
import type { UUID } from "@/lib/api/types";
import {
  formatCurrency,
  formatDate,
  formatNumber,
  ORDER_PAYMENT_STATUS_LABELS,
  ORDER_PAYMENT_STATUS_STYLES,
  ORDER_STATUS_LABELS,
  ORDER_STATUS_STYLES,
} from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";

function Stat({ label, value, testId }: { label: string; value: string; testId: string }) {
  return (
    <div className="rounded-lg border border-slate-200 p-3">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="mt-1 text-base font-semibold text-slate-900" data-testid={testId}>
        {value}
      </p>
    </div>
  );
}

/** Totals and orders from GET /customers/{id}/purchase-history (real orders only). */
export default function CustomerHistory({ customerId }: { customerId: UUID }) {
  const loader = useCallback((signal: AbortSignal) => customersApi.purchaseHistory(customerId, signal), [customerId]);
  const history = useApiData(loader);

  if (history.loading && !history.data) return <LoadingState label="Loading purchase history..." />;
  if (history.error && !history.data) return <ErrorState error={history.error} onRetry={history.reload} />;
  if (!history.data) return null;

  const { summary, top_products: topProducts, orders } = history.data;
  return (
    <section aria-labelledby="customer-history-heading" className="space-y-4">
      <h3 id="customer-history-heading" className="text-sm font-semibold text-slate-900">
        Purchase history
      </h3>

      {orders.length === 0 ? (
        <p className="text-sm text-slate-500">This customer has no orders yet.</p>
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-4">
            <Stat label="Orders" value={formatNumber(summary.order_count)} testId="history-order-count" />
            <Stat label="Total spent" value={formatCurrency(summary.total_spent)} testId="history-total-spent" />
            <Stat label="Average order" value={formatCurrency(summary.average_order_value)} testId="history-average" />
            <Stat label="Balance due" value={formatCurrency(summary.balance_due)} testId="history-balance-due" />
          </div>
          <p className="text-xs text-slate-500">
            {summary.first_order_date
              ? `First order ${formatDate(summary.first_order_date)}, last order ${formatDate(summary.last_order_date)}.`
              : "No completed orders yet."}
            {summary.cancelled_count > 0 &&
              ` ${summary.cancelled_count} cancelled order${summary.cancelled_count === 1 ? " is" : "s are"} listed but not counted.`}
          </p>

          {topProducts.length > 0 && (
            <div>
              <p className="text-xs font-semibold uppercase text-slate-500 mb-2">Top products</p>
              <ul className="space-y-1 text-sm">
                {topProducts.map((product) => (
                  <li key={product.product_id} className="flex justify-between gap-3" data-testid="history-product">
                    <span className="text-slate-700">
                      {product.name ?? "Deleted product"}
                      {product.product_code && <span className="ml-1 text-xs text-slate-400">{product.product_code}</span>}
                    </span>
                    <span className="text-slate-900">
                      {formatNumber(product.quantity)} {product.quantity === 1 ? "unit" : "units"} · {formatCurrency(product.amount)}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="overflow-x-auto rounded-lg border border-slate-200">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-3 py-2">Order</th>
                  <th className="px-3 py-2">Date</th>
                  <th className="px-3 py-2">Status</th>
                  <th className="px-3 py-2">Payment</th>
                  <th className="px-3 py-2 text-right">Total</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {orders.map((order) => (
                  <tr key={order.id} data-testid="history-order">
                    <td className="px-3 py-2">
                      <Link href={`/orders?view=${encodeURIComponent(order.id)}`} className="font-semibold text-blue-600 hover:underline">
                        {order.order_number}
                      </Link>
                    </td>
                    <td className="px-3 py-2 text-slate-600">{formatDate(order.order_date)}</td>
                    <td className="px-3 py-2">
                      <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${ORDER_STATUS_STYLES[order.status]}`}>
                        {ORDER_STATUS_LABELS[order.status]}
                      </span>
                    </td>
                    <td className="px-3 py-2">
                      <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${ORDER_PAYMENT_STATUS_STYLES[order.payment_status]}`}>
                        {ORDER_PAYMENT_STATUS_LABELS[order.payment_status]}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-right text-slate-900">{formatCurrency(order.total_amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
