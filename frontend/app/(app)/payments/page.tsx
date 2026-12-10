"use client";

import { useMemo, useState } from "react";
import Link from "next/link";

import SessionGate from "@/components/auth/SessionGate";
import ListToolbar from "@/components/ui/ListToolbar";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { paymentsApi } from "@/lib/api/payments";
import { formatCurrency, formatDate, PAYMENT_METHOD_LABELS, PAYMENT_STATUS_LABELS, PAYMENT_STATUS_STYLES } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";

/**
 * Read-only register of every payment, newest first. Payments are recorded and
 * changed from the order they belong to, so each row links to that order.
 */
function Payments() {
  const payments = useApiData(paymentsApi.list);
  const [search, setSearch] = useState("");

  const term = search.trim().toLowerCase();
  const visible = useMemo(
    () =>
      (payments.data ?? []).filter((p) => {
        if (!term) return true;
        const haystack = [
          p.payment_reference,
          p.order_number,
          PAYMENT_METHOD_LABELS[p.payment_method],
          PAYMENT_STATUS_LABELS[p.payment_status],
        ]
          .join(" ")
          .toLowerCase();
        return haystack.includes(term);
      }),
    [payments.data, term],
  );

  const count = payments.data?.length ?? 0;

  return (
    <div className="space-y-6">
      <ListToolbar
        title="Payments"
        subtitle={payments.data ? `${count} payment${count === 1 ? "" : "s"}` : "Payments received and pending"}
        search={search}
        onSearch={setSearch}
        searchLabel="Search payments"
        onRefresh={payments.reload}
        refreshing={payments.loading}
      />

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        {payments.loading && !payments.data ? (
          <LoadingState label="Loading payments..." />
        ) : payments.error && !payments.data ? (
          <ErrorState error={payments.error} onRetry={payments.reload} />
        ) : visible.length === 0 ? (
          term ? (
            <EmptyState title="No matching payments" description={`Nothing matches "${search.trim()}".`} />
          ) : (
            <EmptyState title="No payments yet" description="Payments recorded on orders will appear here." />
          )
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-4">Reference</th>
                  <th className="px-6 py-4">Order</th>
                  <th className="px-6 py-4">Date</th>
                  <th className="px-6 py-4">Method</th>
                  <th className="px-6 py-4">Status</th>
                  <th className="px-6 py-4 text-right">Amount</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((payment) => (
                  <tr key={payment.id} className="hover:bg-slate-50">
                    <td className="px-6 py-4 text-sm font-mono text-slate-800">{payment.payment_reference}</td>
                    <td className="px-6 py-4 text-sm">
                      <Link
                        href={`/orders?view=${encodeURIComponent(payment.order_id)}`}
                        className="font-semibold text-blue-600 hover:underline"
                      >
                        {payment.order_number}
                      </Link>
                    </td>
                    <td className="px-6 py-4 text-sm text-slate-600">{formatDate(payment.transaction_date)}</td>
                    <td className="px-6 py-4 text-sm text-slate-700">{PAYMENT_METHOD_LABELS[payment.payment_method]}</td>
                    <td className="px-6 py-4">
                      <span className={`px-3 py-1 rounded-full text-xs font-medium ${PAYMENT_STATUS_STYLES[payment.payment_status]}`}>
                        {PAYMENT_STATUS_LABELS[payment.payment_status]}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-sm text-slate-900 text-right">{formatCurrency(payment.amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

export default function PaymentsPage() {
  return (
    <SessionGate>
      <Payments />
    </SessionGate>
  );
}
