"use client";

import Link from "next/link";
import { useMemo } from "react";
import { ArrowUpRight } from "lucide-react";

import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import type { ApiError } from "@/lib/api/client";
import type { Customer, Order, Product } from "@/lib/api/types";
import { customerName, formatCurrency, formatDate, ORDER_STATUS_LABELS, ORDER_STATUS_STYLES } from "@/lib/format";

interface RecentOrdersProps {
  orders: Order[] | undefined;
  customers: Customer[] | undefined;
  products: Product[] | undefined;
  loading: boolean;
  /** True while the customer or product lists are (re)loading. */
  lookupsLoading?: boolean;
  error: ApiError | null;
  onRetry: () => void;
  limit?: number;
}

export default function RecentOrders({
  orders,
  customers,
  products,
  loading,
  lookupsLoading = false,
  error,
  onRetry,
  limit = 5,
}: RecentOrdersProps) {
  const unknown = (label: string) => (lookupsLoading ? "Loading..." : label);
  const customerById = useMemo(() => new Map((customers ?? []).map((c) => [c.id, c])), [customers]);
  const productById = useMemo(() => new Map((products ?? []).map((p) => [p.id, p])), [products]);

  const recent = useMemo(
    () =>
      [...(orders ?? [])]
        .sort((a, b) => (b.order_date ?? "").localeCompare(a.order_date ?? "") || b.order_number.localeCompare(a.order_number))
        .slice(0, limit),
    [orders, limit],
  );

  const productLabel = (order: Order) => {
    const first = order.items[0];
    if (!first) return "—";
    const name = productById.get(first.product_id)?.name ?? unknown("Unknown product");
    return order.items.length > 1 ? `${name} +${order.items.length - 1} more` : name;
  };

  return (
    <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
      <div className="p-6 flex items-center justify-between">
        <div>
          <h3 className="text-lg font-bold text-slate-900">Recent Orders</h3>
          <p className="text-sm text-slate-500 mt-1">Latest customer transactions</p>
        </div>

        <Link href="/orders" className="flex items-center gap-1 text-sm text-blue-600 font-medium">
          View All
          <ArrowUpRight size={16} />
        </Link>
      </div>

      {loading && !orders ? (
        <LoadingState label="Loading orders..." />
      ) : error && !orders ? (
        <ErrorState error={error} onRetry={onRetry} />
      ) : recent.length === 0 ? (
        <EmptyState title="No orders yet" description="Orders you create will appear here." />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-6 py-4">Order ID</th>
                <th className="px-6 py-4">Customer</th>
                <th className="px-6 py-4">Product</th>
                <th className="px-6 py-4">Date</th>
                <th className="px-6 py-4">Amount</th>
                <th className="px-6 py-4">Status</th>
              </tr>
            </thead>

            <tbody className="divide-y divide-slate-100">
              {recent.map((order) => {
                const customer = customerById.get(order.customer_id);
                return (
                  <tr key={order.id} className="hover:bg-slate-50">
                    <td className="px-6 py-4 text-sm font-semibold text-slate-800">
                      <Link href={`/orders?view=${order.id}`} className="hover:text-blue-600">
                        {order.order_number}
                      </Link>
                    </td>
                    <td className="px-6 py-4 text-sm text-slate-700">{customer ? customerName(customer) : unknown("Unknown customer")}</td>
                    <td className="px-6 py-4 text-sm text-slate-600">{productLabel(order)}</td>
                    <td className="px-6 py-4 text-sm text-slate-500">{formatDate(order.order_date)}</td>
                    <td className="px-6 py-4 text-sm font-semibold text-slate-800">{formatCurrency(order.total_amount)}</td>
                    <td className="px-6 py-4">
                      <span className={`px-3 py-1 rounded-full text-xs font-medium ${ORDER_STATUS_STYLES[order.status]}`}>
                        {ORDER_STATUS_LABELS[order.status]}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
