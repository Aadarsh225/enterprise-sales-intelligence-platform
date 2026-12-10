"use client";

import { useMemo, useState } from "react";
import { ArrowDownUp, History, SlidersHorizontal } from "lucide-react";

import { useAuth } from "@/components/auth/AuthProvider";
import SessionGate from "@/components/auth/SessionGate";
import MovementForm from "@/components/inventory/MovementForm";
import ReorderLevelForm from "@/components/inventory/ReorderLevelForm";
import StockHistory from "@/components/inventory/StockHistory";
import ListToolbar from "@/components/ui/ListToolbar";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { useToast } from "@/components/ui/Toast";
import { inventoryApi } from "@/lib/api/inventory";
import type { StockLevel, StockMovementInput } from "@/lib/api/types";
import { formatNumber, formatSignedQuantity, MOVEMENT_TYPE_LABELS } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";

type Dialog =
  | { kind: "none" }
  | { kind: "move"; stock: StockLevel }
  | { kind: "reorder"; stock: StockLevel }
  | { kind: "history"; stock: StockLevel };

function Inventory() {
  const toast = useToast();
  const { can } = useAuth();
  const levels = useApiData(inventoryApi.levels);
  const [search, setSearch] = useState("");
  const [lowOnly, setLowOnly] = useState(false);
  const [dialog, setDialog] = useState<Dialog>({ kind: "none" });
  // Recording stock and reorder levels follow the product permissions.
  const canManage = can("product:update");

  const lowCount = (levels.data ?? []).filter((l) => l.low_stock).length;
  const term = search.trim().toLowerCase();
  const visible = useMemo(
    () =>
      (levels.data ?? []).filter(
        (l) => (!lowOnly || l.low_stock) && (!term || `${l.product_code} ${l.product_name}`.toLowerCase().includes(term)),
      ),
    [levels.data, lowOnly, term],
  );

  const close = () => setDialog({ kind: "none" });

  const record = async (input: StockMovementInput) => {
    const { movement, stock } = await inventoryApi.recordMovement(input);
    close();
    toast.success(
      `${MOVEMENT_TYPE_LABELS[movement.transaction_type]} of ${formatSignedQuantity(movement.quantity)} recorded for ${stock.product_code}. On hand: ${formatNumber(stock.quantity_on_hand)}.`,
    );
    levels.reload();
  };

  const setReorder = (stock: StockLevel) => async (reorderLevel: number) => {
    const updated = await inventoryApi.setReorderLevel(stock.product_id, reorderLevel);
    close();
    toast.success(`Reorder level for ${updated.product_code} set to ${formatNumber(updated.reorder_level)}.`);
    levels.reload();
  };

  return (
    <div className="space-y-6">
      <ListToolbar
        title="Inventory"
        subtitle={
          levels.data
            ? `${levels.data.length} product${levels.data.length === 1 ? "" : "s"} · ${lowCount} low on stock`
            : "Stock levels and movements"
        }
        search={search}
        onSearch={setSearch}
        searchLabel="Search inventory"
        onRefresh={levels.reload}
        refreshing={levels.loading}
        actions={
          <label className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700">
            <input
              id="low-stock-only"
              type="checkbox"
              checked={lowOnly}
              onChange={(e) => setLowOnly(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300"
            />
            Low stock only
          </label>
        }
      />

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        {levels.loading && !levels.data ? (
          <LoadingState label="Loading stock levels..." />
        ) : levels.error && !levels.data ? (
          <ErrorState error={levels.error} onRetry={levels.reload} />
        ) : visible.length === 0 ? (
          term || lowOnly ? (
            <EmptyState
              title={lowOnly && !term ? "No low-stock products" : "No matching products"}
              description={lowOnly && !term ? "Every tracked product is above its reorder level." : `Nothing matches "${search.trim()}".`}
            />
          ) : (
            <EmptyState title="No products yet" description="Products appear here with their stock once they are created." />
          )
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-4">Product</th>
                  <th className="px-6 py-4 text-right">On hand</th>
                  <th className="px-6 py-4 text-right">Available</th>
                  <th className="px-6 py-4 text-right">Reorder level</th>
                  <th className="px-6 py-4">Stock</th>
                  <th className="px-6 py-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((stock) => (
                  <tr key={stock.product_id} className="hover:bg-slate-50">
                    <td className="px-6 py-4">
                      <p className="text-sm font-semibold text-slate-800">{stock.product_name}</p>
                      <p className="text-xs text-slate-500">
                        {stock.product_code}
                        {!stock.is_active && " · inactive"}
                      </p>
                    </td>
                    <td className="px-6 py-4 text-sm text-slate-800 text-right">{formatNumber(stock.quantity_on_hand)}</td>
                    <td className="px-6 py-4 text-sm text-slate-800 text-right">{formatNumber(stock.quantity_available)}</td>
                    <td className="px-6 py-4 text-sm text-slate-600 text-right">
                      {stock.reorder_level > 0 ? formatNumber(stock.reorder_level) : "Not set"}
                    </td>
                    <td className="px-6 py-4">
                      {stock.low_stock ? (
                        <span className="px-3 py-1 rounded-full text-xs font-medium bg-red-100 text-red-700 whitespace-nowrap">Low stock</span>
                      ) : stock.quantity_available === 0 ? (
                        <span className="px-3 py-1 rounded-full text-xs font-medium bg-slate-200 text-slate-600 whitespace-nowrap">Out of stock</span>
                      ) : (
                        <span className="px-3 py-1 rounded-full text-xs font-medium bg-green-100 text-green-700 whitespace-nowrap">In stock</span>
                      )}
                    </td>
                    <td className="px-6 py-4">
                      <div className="flex justify-end gap-1">
                        <button
                          onClick={() => setDialog({ kind: "history", stock })}
                          aria-label={`History ${stock.product_code}`}
                          className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-blue-600"
                        >
                          <History size={16} />
                        </button>
                        {canManage && (
                          <>
                            <button
                              onClick={() => setDialog({ kind: "move", stock })}
                              aria-label={`Record movement ${stock.product_code}`}
                              className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-blue-600"
                            >
                              <ArrowDownUp size={16} />
                            </button>
                            <button
                              onClick={() => setDialog({ kind: "reorder", stock })}
                              aria-label={`Reorder level ${stock.product_code}`}
                              className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-blue-600"
                            >
                              <SlidersHorizontal size={16} />
                            </button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {dialog.kind === "move" && <MovementForm stock={dialog.stock} onSubmit={record} onClose={close} />}
      {dialog.kind === "reorder" && <ReorderLevelForm stock={dialog.stock} onSubmit={setReorder(dialog.stock)} onClose={close} />}
      {dialog.kind === "history" && <StockHistory stock={dialog.stock} onClose={close} />}
    </div>
  );
}

export default function InventoryPage() {
  return (
    <SessionGate>
      <Inventory />
    </SessionGate>
  );
}
