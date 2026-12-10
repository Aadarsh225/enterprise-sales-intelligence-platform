"use client";

import { useCallback } from "react";
import Link from "next/link";

import Modal from "@/components/ui/Modal";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { inventoryApi } from "@/lib/api/inventory";
import type { StockLevel } from "@/lib/api/types";
import { formatDateTime, formatSignedQuantity, MOVEMENT_TYPE_LABELS } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";

/** The product's inventory ledger, newest first. */
export default function StockHistory({ stock, onClose }: { stock: StockLevel; onClose: () => void }) {
  const loader = useCallback((signal: AbortSignal) => inventoryApi.movementsFor(stock.product_id, signal), [stock.product_id]);
  const movements = useApiData(loader);

  return (
    <Modal title="Stock history" description={`${stock.product_code} · ${stock.product_name}`} onClose={onClose} size="xl">
      {movements.loading && !movements.data ? (
        <LoadingState label="Loading stock history..." />
      ) : movements.error && !movements.data ? (
        <ErrorState error={movements.error} onRetry={movements.reload} />
      ) : movements.data && movements.data.length === 0 ? (
        <p className="rounded-lg border border-dashed border-slate-200 p-4 text-sm text-slate-500">No stock movements recorded yet.</p>
      ) : movements.data ? (
        <div className="overflow-x-auto rounded-lg border border-slate-200">
          <table className="w-full text-left">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">When</th>
                <th className="px-4 py-3">Movement</th>
                <th className="px-4 py-3 text-right">Quantity</th>
                <th className="px-4 py-3">Notes</th>
                <th className="px-4 py-3">By</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {movements.data.map((entry) => (
                <tr key={entry.id} data-testid="movement-row">
                  <td className="px-4 py-3 text-sm text-slate-600 whitespace-nowrap">{formatDateTime(entry.created_at)}</td>
                  <td className="px-4 py-3 text-sm text-slate-800">{MOVEMENT_TYPE_LABELS[entry.transaction_type]}</td>
                  <td className={`px-4 py-3 text-sm text-right font-semibold ${entry.quantity > 0 ? "text-green-700" : "text-red-700"}`}>
                    {formatSignedQuantity(entry.quantity)}
                  </td>
                  <td className="px-4 py-3 text-sm text-slate-700">
                    {entry.reference_type === "ORDER" && entry.reference_id ? (
                      <Link href={`/orders?view=${encodeURIComponent(entry.reference_id)}`} className="text-blue-600 hover:underline">
                        {entry.notes ?? "Order"}
                      </Link>
                    ) : (
                      (entry.notes ?? "—")
                    )}
                  </td>
                  <td className="px-4 py-3 text-sm text-slate-600">{entry.created_by_name ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </Modal>
  );
}
