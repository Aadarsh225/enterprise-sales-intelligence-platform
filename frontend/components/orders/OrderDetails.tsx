"use client";

import { useCallback } from "react";

import DetailList from "@/components/ui/DetailList";
import OrderPayments from "@/components/payments/OrderPayments";
import Modal from "@/components/ui/Modal";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { ordersApi } from "@/lib/api/orders";
import type { Customer, Employee, Product, UUID } from "@/lib/api/types";
import {
  customerName,
  formatCurrency,
  formatDate,
  ORDER_PAYMENT_STATUS_LABELS,
  ORDER_PAYMENT_STATUS_STYLES,
  ORDER_STATUS_LABELS,
  ORDER_STATUS_STYLES,
} from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";

interface OrderDetailsProps {
  id: UUID;
  customers: Customer[];
  products: Product[];
  employees?: Employee[];
  onClose: () => void;
  /** Called after a payment is recorded or changed, so lists can refresh. */
  onPaymentsChanged?: () => void;
}

/** Loads the latest order from GET /orders/{id}; totals are the server's. */
export default function OrderDetails({ id, customers, products, employees = [], onClose, onPaymentsChanged }: OrderDetailsProps) {
  const loader = useCallback((signal: AbortSignal) => ordersApi.get(id, signal), [id]);
  const { data: order, error, loading, reload } = useApiData(loader);
  const customer = order ? customers.find((c) => c.id === order.customer_id) : undefined;
  const salesperson = order?.salesperson_id ? employees.find((e) => e.id === order.salesperson_id) : undefined;
  const productName = (productId: string) => products.find((p) => p.id === productId)?.name ?? "Unknown product";

  return (
    <Modal title={order ? `Order ${order.order_number}` : "Order details"} onClose={onClose} size="xl">
      {loading && !order ? (
        <LoadingState label="Loading order..." />
      ) : error && !order ? (
        <ErrorState error={error} onRetry={reload} />
      ) : order ? (
        <div className="space-y-6">
          <DetailList
            items={[
              {
                label: "Status",
                value: (
                  <span className={`px-3 py-1 rounded-full text-xs font-medium ${ORDER_STATUS_STYLES[order.status]}`}>
                    {ORDER_STATUS_LABELS[order.status]}
                  </span>
                ),
              },
              { label: "Order date", value: formatDate(order.order_date) },
              {
                label: "Salesperson",
                value: order.salesperson_id ? (salesperson ? `${salesperson.full_name} (${salesperson.employee_code})` : "Unknown employee") : "Not assigned",
              },
              { label: "Customer", value: customer ? `${customerName(customer)} (${customer.customer_code})` : "Unknown customer" },
              { label: "Total", value: <span className="font-semibold">{formatCurrency(order.total_amount)}</span> },
              {
                label: "Payment",
                value: (
                  <span
                    className={`px-3 py-1 rounded-full text-xs font-medium ${ORDER_PAYMENT_STATUS_STYLES[order.payment_status]}`}
                    data-testid="order-payment-status"
                  >
                    {ORDER_PAYMENT_STATUS_LABELS[order.payment_status]}
                  </span>
                ),
              },
              { label: "Amount paid", value: <span data-testid="order-amount-paid">{formatCurrency(order.amount_paid)}</span> },
              { label: "Pending payments", value: <span data-testid="order-amount-pending">{formatCurrency(order.amount_pending)}</span> },
              {
                label: "Balance due",
                value: (
                  <span className="font-semibold" data-testid="order-balance-due">
                    {formatCurrency(order.balance_due)}
                  </span>
                ),
              },
              { label: "Shipping address", value: <span className="whitespace-pre-line">{order.shipping_address}</span> },
              { label: "Billing address", value: <span className="whitespace-pre-line">{order.billing_address}</span> },
              { label: "Notes", value: order.notes },
              { label: "Order ID", value: <span className="font-mono text-xs">{order.id}</span> },
            ]}
          />

          <div className="overflow-x-auto rounded-lg border border-slate-200">
            <table className="w-full text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Product</th>
                  <th className="px-4 py-3 text-right">Quantity</th>
                  <th className="px-4 py-3 text-right">Unit price</th>
                  <th className="px-4 py-3 text-right">Subtotal</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {order.items.map((item) => (
                  <tr key={item.id}>
                    <td className="px-4 py-3 text-sm text-slate-800">{productName(item.product_id)}</td>
                    <td className="px-4 py-3 text-sm text-slate-700 text-right">{item.quantity}</td>
                    <td className="px-4 py-3 text-sm text-slate-700 text-right">{formatCurrency(item.unit_price)}</td>
                    <td className="px-4 py-3 text-sm text-slate-900 text-right">{formatCurrency(item.subtotal)}</td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr className="bg-slate-50">
                  <td colSpan={3} className="px-4 py-3 text-sm font-semibold text-slate-700 text-right">
                    Total
                  </td>
                  <td className="px-4 py-3 text-sm font-bold text-slate-900 text-right" data-testid="order-total">
                    {formatCurrency(order.total_amount)}
                  </td>
                </tr>
              </tfoot>
            </table>
          </div>

          <OrderPayments
            order={order}
            onChanged={() => {
              reload();
              onPaymentsChanged?.();
            }}
          />
        </div>
      ) : null}
    </Modal>
  );
}
