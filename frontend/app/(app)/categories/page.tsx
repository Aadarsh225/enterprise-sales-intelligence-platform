"use client";

import { useMemo, useState } from "react";
import { Pencil, Plus, Trash2 } from "lucide-react";

import { useAuth } from "@/components/auth/AuthProvider";
import SessionGate from "@/components/auth/SessionGate";
import CategoryForm from "@/components/catalog/CategoryForm";
import ConfirmDialog from "@/components/ui/ConfirmDialog";
import ListToolbar from "@/components/ui/ListToolbar";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { useToast } from "@/components/ui/Toast";
import { Button } from "@/components/ui/form";
import { categoriesApi } from "@/lib/api/categories";
import { ApiError } from "@/lib/api/client";
import type { Category, CategoryInput } from "@/lib/api/types";
import { formatNumber } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";

type Dialog = { kind: "none" } | { kind: "create" } | { kind: "edit"; category: Category } | { kind: "delete"; category: Category };

// Categories are part of the product catalogue and follow the product permissions.
function Categories() {
  const toast = useToast();
  const { can } = useAuth();
  const categories = useApiData(categoriesApi.list);
  const [search, setSearch] = useState("");
  const [dialog, setDialog] = useState<Dialog>({ kind: "none" });
  const { pending: deleting, acquire: acquireDelete, release: releaseDelete } = useSubmitLock();
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const term = search.trim().toLowerCase();
  const visible = useMemo(
    () => (categories.data ?? []).filter((c) => !term || `${c.name} ${c.description ?? ""}`.toLowerCase().includes(term)),
    [categories.data, term],
  );

  const close = () => {
    setDialog({ kind: "none" });
    setDeleteError(null);
  };

  const create = async (input: CategoryInput) => {
    const created = await categoriesApi.create(input);
    close();
    toast.success(`Category ${created.name} created.`);
    categories.reload();
  };

  const update = (id: string) => async (input: CategoryInput) => {
    const updated = await categoriesApi.update(id, input);
    close();
    toast.success(`Category ${updated.name} updated.`);
    categories.reload();
  };

  const remove = async (category: Category) => {
    if (!acquireDelete()) return;
    setDeleteError(null);
    try {
      await categoriesApi.remove(category.id);
      close();
      toast.success(`Category ${category.name} deleted.`);
      categories.reload();
    } catch (error) {
      setDeleteError(error instanceof ApiError ? error.message : "The category could not be deleted.");
    } finally {
      releaseDelete();
    }
  };

  return (
    <div className="space-y-6">
      <ListToolbar
        title="Categories"
        subtitle={categories.data ? `${categories.data.length} categor${categories.data.length === 1 ? "y" : "ies"}` : "Product categories"}
        search={search}
        onSearch={setSearch}
        searchLabel="Search categories"
        onRefresh={categories.reload}
        refreshing={categories.loading}
        actions={
          can("product:create") ? (
            <Button onClick={() => setDialog({ kind: "create" })}>
              <Plus size={16} />
              New category
            </Button>
          ) : undefined
        }
      />

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        {categories.loading && !categories.data ? (
          <LoadingState label="Loading categories..." />
        ) : categories.error && !categories.data ? (
          <ErrorState error={categories.error} onRetry={categories.reload} />
        ) : visible.length === 0 ? (
          term ? (
            <EmptyState title="No matching categories" description={`Nothing matches "${search.trim()}".`} />
          ) : (
            <EmptyState
              title="No categories yet"
              description={can("product:create") ? "Create categories to group your products." : "Categories will appear here once they are added."}
            />
          )
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-4">Name</th>
                  <th className="px-6 py-4">Description</th>
                  <th className="px-6 py-4 text-right">Products</th>
                  <th className="px-6 py-4">Status</th>
                  <th className="px-6 py-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((category) => (
                  <tr key={category.id} className="hover:bg-slate-50">
                    <td className="px-6 py-4 text-sm font-semibold text-slate-800">{category.name}</td>
                    <td className="px-6 py-4 text-sm text-slate-600">{category.description ?? "—"}</td>
                    <td className="px-6 py-4 text-sm text-slate-800 text-right">{formatNumber(category.product_count)}</td>
                    <td className="px-6 py-4">
                      <span
                        className={`px-3 py-1 rounded-full text-xs font-medium ${
                          category.is_active ? "bg-green-100 text-green-700" : "bg-slate-200 text-slate-600"
                        }`}
                      >
                        {category.is_active ? "Active" : "Inactive"}
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      <div className="flex justify-end gap-1">
                        {can("product:update") && (
                          <button
                            onClick={() => setDialog({ kind: "edit", category })}
                            aria-label={`Edit ${category.name}`}
                            className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-blue-600"
                          >
                            <Pencil size={16} />
                          </button>
                        )}
                        {can("product:delete") && (
                          <button
                            onClick={() => setDialog({ kind: "delete", category })}
                            aria-label={`Delete ${category.name}`}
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

      {dialog.kind === "create" && <CategoryForm onSubmit={create} onClose={close} />}
      {dialog.kind === "edit" && <CategoryForm category={dialog.category} onSubmit={update(dialog.category.id)} onClose={close} />}
      {dialog.kind === "delete" && (
        <ConfirmDialog
          title="Delete category"
          message={`Delete ${dialog.category.name}? This cannot be undone. Categories assigned to products cannot be deleted; deactivate them instead.`}
          confirmLabel="Delete category"
          busy={deleting}
          error={deleteError}
          onConfirm={() => remove(dialog.category)}
          onCancel={close}
        />
      )}
    </div>
  );
}

export default function CategoriesPage() {
  return (
    <SessionGate>
      <Categories />
    </SessionGate>
  );
}
