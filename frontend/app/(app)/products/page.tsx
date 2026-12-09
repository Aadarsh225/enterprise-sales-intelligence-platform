"use client";

import { useMemo, useState } from "react";
import { Eye, Pencil, Plus, Trash2 } from "lucide-react";

import { useAuth } from "@/components/auth/AuthProvider";
import SessionGate from "@/components/auth/SessionGate";
import ProductDetails from "@/components/products/ProductDetails";
import ProductForm from "@/components/products/ProductForm";
import ConfirmDialog from "@/components/ui/ConfirmDialog";
import ListToolbar from "@/components/ui/ListToolbar";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { useToast } from "@/components/ui/Toast";
import { Button } from "@/components/ui/form";
import { ApiError } from "@/lib/api/client";
import { productsApi } from "@/lib/api/products";
import type { Product, ProductInput } from "@/lib/api/types";
import { formatCurrency, formatNumber } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";

type Dialog =
  | { kind: "none" }
  | { kind: "create" }
  | { kind: "edit"; product: Product }
  | { kind: "view"; product: Product }
  | { kind: "delete"; product: Product };

function Products() {
  const toast = useToast();
  const { can } = useAuth();
  const products = useApiData(productsApi.list);
  const [search, setSearch] = useState("");
  const [dialog, setDialog] = useState<Dialog>({ kind: "none" });
  const { pending: deleting, acquire: acquireDelete, release: releaseDelete } = useSubmitLock();
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const term = search.trim().toLowerCase();
  const visible = useMemo(
    () =>
      (products.data ?? []).filter(
        (p) => !term || [p.product_code, p.name, p.sku, p.description].filter(Boolean).join(" ").toLowerCase().includes(term),
      ),
    [products.data, term],
  );
  const close = () => {
    setDialog({ kind: "none" });
    setDeleteError(null);
  };

  const create = async (input: ProductInput) => {
    const created = await productsApi.create(input);
    close();
    toast.success(`Product ${created.product_code} created.`);
    products.reload();
  };

  const update = (id: string) => async (input: ProductInput) => {
    const updated = await productsApi.update(id, input);
    close();
    toast.success(`Product ${updated.product_code} updated.`);
    products.reload();
  };

  const remove = async (product: Product) => {
    if (!acquireDelete()) return;
    setDeleteError(null);
    try {
      await productsApi.remove(product.id);
      close();
      toast.success(`Product ${product.product_code} deleted.`);
      products.reload();
    } catch (error) {
      setDeleteError(error instanceof ApiError ? error.message : "The product could not be deleted.");
    } finally {
      releaseDelete();
    }
  };

  return (
    <div className="space-y-6">
      <ListToolbar
        title="Products"
        subtitle={products.data ? `${products.data.length} product${products.data.length === 1 ? "" : "s"}` : "Product catalogue"}
        search={search}
        onSearch={setSearch}
        searchLabel="Search products"
        onRefresh={products.reload}
        refreshing={products.loading}
        actions={
          can("product:create") ? (
            <Button onClick={() => setDialog({ kind: "create" })}>
              <Plus size={16} />
              New product
            </Button>
          ) : undefined
        }
      />

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        {products.loading && !products.data ? (
          <LoadingState label="Loading products..." />
        ) : products.error && !products.data ? (
          <ErrorState error={products.error} onRetry={products.reload} />
        ) : visible.length === 0 ? (
          term ? (
            <EmptyState title="No matching products" description={`Nothing matches "${search.trim()}".`} />
          ) : (
            <EmptyState
              title="No products yet"
              description={can("product:create") ? "Add your first product to the catalogue." : "Products will appear here once they are added."}
            />
          )
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-4">Code</th>
                  <th className="px-6 py-4">Name</th>
                  <th className="px-6 py-4">SKU</th>
                  <th className="px-6 py-4 text-right">Unit price</th>
                  <th className="px-6 py-4 text-right">Cost</th>
                  <th className="px-6 py-4 text-right">Stock</th>
                  <th className="px-6 py-4">Status</th>
                  <th className="px-6 py-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((product) => (
                  <tr key={product.id} className="hover:bg-slate-50">
                    <td className="px-6 py-4 text-sm font-semibold text-slate-800">{product.product_code}</td>
                    <td className="px-6 py-4 text-sm text-slate-700">{product.name}</td>
                    <td className="px-6 py-4 text-sm text-slate-600">{product.sku ?? "—"}</td>
                    <td className="px-6 py-4 text-sm text-slate-800 text-right">{formatCurrency(product.unit_price)}</td>
                    <td className="px-6 py-4 text-sm text-slate-600 text-right">{formatCurrency(product.cost_price)}</td>
                    <td className="px-6 py-4 text-sm text-slate-800 text-right">{formatNumber(product.quantity_on_hand)}</td>
                    <td className="px-6 py-4">
                      <span
                        className={`px-3 py-1 rounded-full text-xs font-medium ${
                          product.is_active ? "bg-green-100 text-green-700" : "bg-slate-200 text-slate-600"
                        }`}
                      >
                        {product.is_active ? "Active" : "Inactive"}
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      <div className="flex justify-end gap-1">
                        <button
                          onClick={() => setDialog({ kind: "view", product })}
                          aria-label={`View ${product.product_code}`}
                          className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-blue-600"
                        >
                          <Eye size={16} />
                        </button>
                        {can("product:update") && (
                          <button
                            onClick={() => setDialog({ kind: "edit", product })}
                            aria-label={`Edit ${product.product_code}`}
                            className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-blue-600"
                          >
                            <Pencil size={16} />
                          </button>
                        )}
                        {can("product:delete") && (
                          <button
                            onClick={() => setDialog({ kind: "delete", product })}
                            aria-label={`Delete ${product.product_code}`}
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

      {dialog.kind === "create" && <ProductForm onSubmit={create} onClose={close} />}
      {dialog.kind === "edit" && <ProductForm product={dialog.product} onSubmit={update(dialog.product.id)} onClose={close} />}
      {dialog.kind === "view" && <ProductDetails id={dialog.product.id} onClose={close} />}
      {dialog.kind === "delete" && (
        <ConfirmDialog
          title="Delete product"
          message={`Delete ${dialog.product.name} (${dialog.product.product_code})? This cannot be undone. Products used in orders cannot be deleted.`}
          confirmLabel="Delete product"
          busy={deleting}
          error={deleteError}
          onConfirm={() => remove(dialog.product)}
          onCancel={close}
        />
      )}
    </div>
  );
}

export default function ProductsPage() {
  return (
    <SessionGate>
      <Products />
    </SessionGate>
  );
}
