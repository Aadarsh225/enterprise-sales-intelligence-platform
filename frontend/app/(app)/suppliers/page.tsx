"use client";

import { useMemo, useState } from "react";
import { Pencil, Plus, Trash2 } from "lucide-react";

import { useAuth } from "@/components/auth/AuthProvider";
import SessionGate from "@/components/auth/SessionGate";
import SupplierForm from "@/components/catalog/SupplierForm";
import ConfirmDialog from "@/components/ui/ConfirmDialog";
import ListToolbar from "@/components/ui/ListToolbar";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { useToast } from "@/components/ui/Toast";
import { Button } from "@/components/ui/form";
import { ApiError } from "@/lib/api/client";
import { suppliersApi } from "@/lib/api/suppliers";
import type { Supplier, SupplierInput } from "@/lib/api/types";
import { formatNumber } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";

type Dialog = { kind: "none" } | { kind: "create" } | { kind: "edit"; supplier: Supplier } | { kind: "delete"; supplier: Supplier };

// Suppliers are part of the product catalogue and follow the product permissions.
function Suppliers() {
  const toast = useToast();
  const { can } = useAuth();
  const suppliers = useApiData(suppliersApi.list);
  const [search, setSearch] = useState("");
  const [dialog, setDialog] = useState<Dialog>({ kind: "none" });
  const { pending: deleting, acquire: acquireDelete, release: releaseDelete } = useSubmitLock();
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const term = search.trim().toLowerCase();
  const visible = useMemo(
    () =>
      (suppliers.data ?? []).filter(
        (s) => !term || [s.supplier_code, s.name, s.email, s.city, s.country].filter(Boolean).join(" ").toLowerCase().includes(term),
      ),
    [suppliers.data, term],
  );

  const close = () => {
    setDialog({ kind: "none" });
    setDeleteError(null);
  };

  const create = async (input: SupplierInput) => {
    const created = await suppliersApi.create(input);
    close();
    toast.success(`Supplier ${created.supplier_code} created.`);
    suppliers.reload();
  };

  const update = (id: string) => async (input: SupplierInput) => {
    const updated = await suppliersApi.update(id, input);
    close();
    toast.success(`Supplier ${updated.supplier_code} updated.`);
    suppliers.reload();
  };

  const remove = async (supplier: Supplier) => {
    if (!acquireDelete()) return;
    setDeleteError(null);
    try {
      await suppliersApi.remove(supplier.id);
      close();
      toast.success(`Supplier ${supplier.supplier_code} deleted.`);
      suppliers.reload();
    } catch (error) {
      setDeleteError(error instanceof ApiError ? error.message : "The supplier could not be deleted.");
    } finally {
      releaseDelete();
    }
  };

  return (
    <div className="space-y-6">
      <ListToolbar
        title="Suppliers"
        subtitle={suppliers.data ? `${suppliers.data.length} supplier${suppliers.data.length === 1 ? "" : "s"}` : "Product suppliers"}
        search={search}
        onSearch={setSearch}
        searchLabel="Search suppliers"
        onRefresh={suppliers.reload}
        refreshing={suppliers.loading}
        actions={
          can("product:create") ? (
            <Button onClick={() => setDialog({ kind: "create" })}>
              <Plus size={16} />
              New supplier
            </Button>
          ) : undefined
        }
      />

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        {suppliers.loading && !suppliers.data ? (
          <LoadingState label="Loading suppliers..." />
        ) : suppliers.error && !suppliers.data ? (
          <ErrorState error={suppliers.error} onRetry={suppliers.reload} />
        ) : visible.length === 0 ? (
          term ? (
            <EmptyState title="No matching suppliers" description={`Nothing matches "${search.trim()}".`} />
          ) : (
            <EmptyState
              title="No suppliers yet"
              description={can("product:create") ? "Add the suppliers you buy products from." : "Suppliers will appear here once they are added."}
            />
          )
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-4">Code</th>
                  <th className="px-6 py-4">Name</th>
                  <th className="px-6 py-4">Contact</th>
                  <th className="px-6 py-4">Location</th>
                  <th className="px-6 py-4 text-right">Products</th>
                  <th className="px-6 py-4">Status</th>
                  <th className="px-6 py-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((supplier) => (
                  <tr key={supplier.id} className="hover:bg-slate-50">
                    <td className="px-6 py-4 text-sm font-semibold text-slate-800">{supplier.supplier_code}</td>
                    <td className="px-6 py-4 text-sm text-slate-700">{supplier.name}</td>
                    <td className="px-6 py-4 text-sm text-slate-600">{[supplier.email, supplier.phone].filter(Boolean).join(" · ") || "—"}</td>
                    <td className="px-6 py-4 text-sm text-slate-600">{[supplier.city, supplier.country].filter(Boolean).join(", ") || "—"}</td>
                    <td className="px-6 py-4 text-sm text-slate-800 text-right">{formatNumber(supplier.product_count)}</td>
                    <td className="px-6 py-4">
                      <span
                        className={`px-3 py-1 rounded-full text-xs font-medium ${
                          supplier.is_active ? "bg-green-100 text-green-700" : "bg-slate-200 text-slate-600"
                        }`}
                      >
                        {supplier.is_active ? "Active" : "Inactive"}
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      <div className="flex justify-end gap-1">
                        {can("product:update") && (
                          <button
                            onClick={() => setDialog({ kind: "edit", supplier })}
                            aria-label={`Edit ${supplier.supplier_code}`}
                            className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-blue-600"
                          >
                            <Pencil size={16} />
                          </button>
                        )}
                        {can("product:delete") && (
                          <button
                            onClick={() => setDialog({ kind: "delete", supplier })}
                            aria-label={`Delete ${supplier.supplier_code}`}
                            className="p-2 rounded-lg text-slate-500 hover:bg-red-50 hover:text-red-600"
                          >
                            <Trash2 size={16} />
                          </button>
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

      {dialog.kind === "create" && <SupplierForm onSubmit={create} onClose={close} />}
      {dialog.kind === "edit" && <SupplierForm supplier={dialog.supplier} onSubmit={update(dialog.supplier.id)} onClose={close} />}
      {dialog.kind === "delete" && (
        <ConfirmDialog
          title="Delete supplier"
          message={`Delete ${dialog.supplier.name} (${dialog.supplier.supplier_code})? This cannot be undone. Suppliers assigned to products cannot be deleted; deactivate them instead.`}
          confirmLabel="Delete supplier"
          busy={deleting}
          error={deleteError}
          onConfirm={() => remove(dialog.supplier)}
          onCancel={close}
        />
      )}
    </div>
  );
}

export default function SuppliersPage() {
  return (
    <SessionGate>
      <Suppliers />
    </SessionGate>
  );
}
