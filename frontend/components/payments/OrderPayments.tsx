"use client";

import { useCallback, useState } from "react";
import { Plus } from "lucide-react";

import { useAuth } from "@/components/auth/AuthProvider";
import PaymentForm from "@/components/payments/PaymentForm";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { useToast } from "@/components/ui/Toast";
import { Button } from "@/components/ui/form";
import { ApiError } from "@/lib/api/client";
import { paymentsApi } from "@/lib/api/payments";
import type { Order, Payment, PaymentInput, PaymentStatus } from "@/lib/api/types";
import { formatCurrency, formatDate, PAYMENT_METHOD_LABELS, PAYMENT_STATUS_LABELS, PAYMENT_STATUS_STYLES } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";

type Action = { kind: "status"; to: PaymentStatus; label: string; danger?: boolean } | { kind: "delete"; label: string; danger: true };

/** Actions the backend allows from each status (see app/services/payments.py). */
const STATUS_ACTIONS: Record<PaymentStatus, Action[]> = {
  PENDING: [
    { kind: "status", to: "COMPLETED", label: "Mark completed" },
    { kind: "status", to: "FAILED", label: "Mark failed", danger: true },
    { kind: "status", to: "CANCELLED", label: "Cancel payment", danger: true },
  ],
  COMPLETED: [{ kind: "status", to: "REFUNDED", label: "Refund", danger: true }],
  FAILED: [],
  REFUNDED: [],
  CANCELLED: [],
};

/** Completed and refunded payments are financial records and cannot be deleted. */
const DELETABLE: PaymentStatus[] = ["PENDING", "FAILED", "CANCELLED"];

interface OrderPaymentsProps {
  order: Order;
  /** Called after any payment change so the order summary can be reloaded. */
  onChanged: () => void;
}

export default function OrderPayments({ order, onChanged }: OrderPaymentsProps) {
  const toast = useToast();
  const { can } = useAuth();
  const loader = useCallback((signal: AbortSignal) => paymentsApi.listForOrder(order.id, signal), [order.id]);
  const payments = useApiData(loader);
  const [adding, setAdding] = useState(false);
  const [confirm, setConfirm] = useState<{ payment: Payment; action: Action } | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const { pending: busy, acquire, release } = useSubmitLock();

  const available = Math.max(order.total_amount - order.amount_paid - order.amount_pending, 0);
  const canRecord = can("order:create") && order.status !== "CANCELLED" && Math.round(available * 100) > 0;

  const changed = () => {
    payments.reload();
    onChanged();
  };

  const record = async (input: PaymentInput) => {
    const created = await paymentsApi.create(input);
    setAdding(false);
    toast.success(`Payment ${created.payment_reference} of ${formatCurrency(created.amount)} recorded.`);
    changed();
  };

  const run = async (payment: Payment, action: Action) => {
    if (!acquire()) return;
    setActionError(null);
    try {
      if (action.kind === "delete") {
        await paymentsApi.remove(payment.id);
        toast.success(`Payment ${payment.payment_reference} deleted.`);
      } else {
        // Only the status changes; reference and date are kept when omitted.
        await paymentsApi.update(payment.id, {
          payment_method: payment.payment_method,
          payment_status: action.to,
          amount: payment.amount.toFixed(2),
        });
        toast.success(`Payment ${payment.payment_reference} is now ${PAYMENT_STATUS_LABELS[action.to].toLowerCase()}.`);
      }
      setConfirm(null);
      changed();
    } catch (error) {
      setActionError(error instanceof ApiError ? error.message : "The payment could not be updated.");
    } finally {
      release();
    }
  };

  const actionsFor = (payment: Payment): Action[] => [
    ...(can("order:update") ? STATUS_ACTIONS[payment.payment_status] : []),
    ...(can("order:delete") && DELETABLE.includes(payment.payment_status)
      ? [{ kind: "delete", label: "Delete", danger: true } as const]
      : []),
  ];

  return (
    <section aria-labelledby="order-payments-heading" className="space-y-3">
      <div className="flex items-center justify-between gap-3">
        <h3 id="order-payments-heading" className="text-sm font-semibold text-slate-800">
          Payments
        </h3>
        {canRecord && !adding && (
          <Button variant="secondary" onClick={() => setAdding(true)}>
            <Plus size={16} />
            Record payment
          </Button>
        )}
      </div>

      {adding && <PaymentForm orderId={order.id} available={available} onSubmit={record} onCancel={() => setAdding(false)} />}

      {confirm && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900" role="alertdialog" aria-label="Confirm payment change">
          <p>
            {confirm.action.label} for payment {confirm.payment.payment_reference} ({formatCurrency(confirm.payment.amount)})?
            {confirm.action.danger ? " This cannot be undone." : ""}
          </p>
          {actionError && (
            <p className="mt-2 text-red-700" role="alert">
              {actionError}
            </p>
          )}
          <div className="mt-3 flex justify-end gap-2">
            <Button variant="secondary" onClick={() => { setConfirm(null); setActionError(null); }} disabled={busy}>
              Keep payment
            </Button>
            <Button variant={confirm.action.danger ? "danger" : "primary"} onClick={() => run(confirm.payment, confirm.action)} disabled={busy}>
              {busy ? "Saving..." : `Confirm ${confirm.action.label.toLowerCase()}`}
            </Button>
          </div>
        </div>
      )}

      {payments.loading && !payments.data ? (
        <LoadingState label="Loading payments..." />
      ) : payments.error && !payments.data ? (
        <ErrorState error={payments.error} onRetry={payments.reload} />
      ) : payments.data && payments.data.length === 0 ? (
        <p className="rounded-lg border border-dashed border-slate-200 p-4 text-sm text-slate-500">No payments recorded for this order.</p>
      ) : payments.data ? (
        <div className="overflow-x-auto rounded-lg border border-slate-200">
          <table className="w-full text-left">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Reference</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Method</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Amount</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {payments.data.map((payment) => (
                <tr key={payment.id} data-testid="payment-row">
                  <td className="px-4 py-3 text-sm font-mono text-slate-800">{payment.payment_reference}</td>
                  <td className="px-4 py-3 text-sm text-slate-600">{formatDate(payment.transaction_date)}</td>
                  <td className="px-4 py-3 text-sm text-slate-700">{PAYMENT_METHOD_LABELS[payment.payment_method]}</td>
                  <td className="px-4 py-3">
                    <span className={`px-3 py-1 rounded-full text-xs font-medium ${PAYMENT_STATUS_STYLES[payment.payment_status]}`}>
                      {PAYMENT_STATUS_LABELS[payment.payment_status]}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-sm text-slate-900 text-right">{formatCurrency(payment.amount)}</td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap justify-end gap-1">
                      {actionsFor(payment).map((action) => (
                        <button
                          key={action.label}
                          onClick={() => {
                            setActionError(null);
                            setConfirm({ payment, action });
                          }}
                          disabled={busy}
                          aria-label={`${action.label} ${payment.payment_reference}`}
                          className={`rounded-md px-2 py-1 text-xs font-medium disabled:opacity-60 ${
                            action.danger ? "text-red-600 hover:bg-red-50" : "text-blue-600 hover:bg-blue-50"
                          }`}
                        >
                          {action.label}
                        </button>
                      ))}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </section>
  );
}
