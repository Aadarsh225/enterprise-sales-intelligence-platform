"use client";

import { Suspense, useMemo, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Eye, Pencil, Plus, Trash2 } from "lucide-react";

import { useAuth } from "@/components/auth/AuthProvider";
import SessionGate from "@/components/auth/SessionGate";
import OrderDetails from "@/components/orders/OrderDetails";
import OrderForm from "@/components/orders/OrderForm";
import ConfirmDialog from "@/components/ui/ConfirmDialog";
import ListToolbar from "@/components/ui/ListToolbar";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { useToast } from "@/components/ui/Toast";
import { Button, UUID_PATTERN } from "@/components/ui/form";
import { ApiError } from "@/lib/api/client";
import { customersApi } from "@/lib/api/customers";
import { employeesApi } from "@/lib/api/employees";
import { ordersApi } from "@/lib/api/orders";
import { productsApi } from "@/lib/api/products";
import type { Order, OrderInput } from "@/lib/api/types";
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
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";

type Dialog =
  | { kind: "none" }
  | { kind: "create" }
  | { kind: "edit"; order: Order }
  | { kind: "delete"; order: Order };

function Orders() {
  const toast = useToast();
  const { can, user } = useAuth();
  // Only managers and administrators may agree a price other than the catalogue price.
  const priceLocked = !user?.roles.some((role) => role === "ADMIN" || role === "MANAGER");
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const orders = useApiData(ordersApi.list);
  const customers = useApiData(customersApi.list);
  const products = useApiData(productsApi.list);
  const employees = useApiData(employeesApi.list);
  const [search, setSearch] = useState("");
  const [dialog, setDialog] = useState<Dialog>({ kind: "none" });
  const { pending: deleting, acquire: acquireDelete, release: releaseDelete } = useSubmitLock();
  const [deleteError, setDeleteError] = useState<string | null>(null);

  // The details dialog is driven by ?view=<id> so dashboard links can deep-link to an order.
  const viewParam = searchParams.get("view");
  const viewId = viewParam && UUID_PATTERN.test(viewParam) ? viewParam : null;
  const openView = (id: string) => router.push(`${pathname}?view=${encodeURIComponent(id)}`, { scroll: false });
  const closeView = () => router.replace(pathname, { scroll: false });

  const customerById = useMemo(() => new Map((customers.data ?? []).map((c) => [c.id, c])), [customers.data]);
  // Employees are optional: if they fail to load, the salesperson field is hidden.
  const lookupsReady = Boolean(customers.data && products.data && (employees.data || employees.error));
  const lookupsError = customers.error ?? products.error;

  const describeCustomer = (id: string) => {
    if (!customers.data) return customers.loading ? "Loading..." : "—";
    const customer = customerById.get(id);
    return customer ? customerName(customer) : "Unknown customer";
  };

  const term = search.trim().toLowerCase();
  const visible = useMemo(
    () =>
      (orders.data ?? []).filter((o) => {
        if (!term) return true;
        const customer = customerById.get(o.customer_id);
        const haystack = [o.order_number, ORDER_STATUS_LABELS[o.status], ORDER_PAYMENT_STATUS_LABELS[o.payment_status], customer ? customerName(customer) : "", customer?.customer_code]
          .filter(Boolean)
          .join(" ")
          .toLowerCase();
        return haystack.includes(term);
      }),
    [orders.data, customerById, term],
  );

  const reloadAll = () => {
    orders.reload();
    customers.reload();
    products.reload();
    employees.reload();
  };

  const close = () => {
    setDialog({ kind: "none" });
    setDeleteError(null);
  };

  const create = async (input: OrderInput) => {
    const created = await ordersApi.create(input);
    close();
    toast.success(`Order ${created.order_number} created. Total ${formatCurrency(created.total_amount)}.`);
    orders.reload();
    // Orders take and return stock.
    products.reload();
  };

  const update = (id: string) => async (input: OrderInput) => {
    const updated = await ordersApi.update(id, input);
    close();
    toast.success(`Order ${updated.order_number} updated. Total ${formatCurrency(updated.total_amount)}.`);
    orders.reload();
    // Orders take and return stock.
    products.reload();
  };

  const remove = async (order: Order) => {
    if (!acquireDelete()) return;
    setDeleteError(null);
    try {
      await ordersApi.remove(order.id);
      close();
      toast.success(`Order ${order.order_number} deleted.`);
      orders.reload();
      // Orders take and return stock.
      products.reload();
    } catch (error) {
      setDeleteError(error instanceof ApiError ? error.message : "The order could not be deleted.");
    } finally {
      releaseDelete();
    }
  };

  const openForm = (next: Dialog) => {
    if (!lookupsReady) {
      toast.error(lookupsError ? "Customers and products could not be loaded. Refresh and try again." : "Still loading customers and products...");
      return;
    }
    setDialog(next);
  };

  return (
    <div className="space-y-6">
      <ListToolbar
        title="Orders"
        subtitle={orders.data ? `${orders.data.length} order${orders.data.length === 1 ? "" : "s"}` : "Sales orders"}
        search={search}
        onSearch={setSearch}
        searchLabel="Search orders"
        onRefresh={reloadAll}
        refreshing={orders.loading || customers.loading || products.loading}
        actions={
          can("order:create") ? (
            <Button onClick={() => openForm({ kind: "create" })}>
              <Plus size={16} />
              New order
            </Button>
          ) : undefined
        }
      />

      {lookupsError && orders.data && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800" role="status">
          Customer or product names could not be loaded ({lookupsError.message}). Orders are shown without them.
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        {orders.loading && !orders.data ? (
          <LoadingState label="Loading orders..." />
        ) : orders.error && !orders.data ? (
          <ErrorState error={orders.error} onRetry={orders.reload} />
        ) : visible.length === 0 ? (
          term ? (
            <EmptyState title="No matching orders" description={`Nothing matches "${search.trim()}".`} />
          ) : (
            <EmptyState
              title="No orders yet"
              description={can("order:create") ? "Create an order to see it here." : "Orders will appear here once they are placed."}
            />
          )
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-4">Order</th>
                  <th className="px-6 py-4">Customer</th>
                  <th className="px-6 py-4">Date</th>
                  <th className="px-6 py-4 text-right">Items</th>
                  <th className="px-6 py-4 text-right">Total</th>
                  <th className="px-6 py-4">Status</th>
                  <th className="px-6 py-4">Payment</th>
                  <th className="px-6 py-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((order) => (
                  <tr key={order.id} className="hover:bg-slate-50">
                    <td className="px-6 py-4 text-sm font-semibold text-slate-800">{order.order_number}</td>
                    <td className="px-6 py-4 text-sm text-slate-700">{describeCustomer(order.customer_id)}</td>
                    <td className="px-6 py-4 text-sm text-slate-600">{formatDate(order.order_date)}</td>
                    <td className="px-6 py-4 text-sm text-slate-700 text-right">{order.items.length}</td>
                    <td className="px-6 py-4 text-sm text-slate-800 text-right">{formatCurrency(order.total_amount)}</td>
                    <td className="px-6 py-4">
                      <span className={`px-3 py-1 rounded-full text-xs font-medium ${ORDER_STATUS_STYLES[order.status]}`}>
                        {ORDER_STATUS_LABELS[order.status]}
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      <span
                        className={`px-3 py-1 rounded-full text-xs font-medium whitespace-nowrap ${ORDER_PAYMENT_STATUS_STYLES[order.payment_status]}`}
                        title={`Paid ${formatCurrency(order.amount_paid)}, balance ${formatCurrency(order.balance_due)}`}
                      >
                        {ORDER_PAYMENT_STATUS_LABELS[order.payment_status]}
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      <div className="flex justify-end gap-1">
                        <button
                          onClick={() => openView(order.id)}
                          aria-label={`View ${order.order_number}`}
                          className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-blue-600"
                        >
                          <Eye size={16} />
                        </button>
                        {can("order:update") && (
                          <button
                            onClick={() => openForm({ kind: "edit", order })}
                            aria-label={`Edit ${order.order_number}`}
                            className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-blue-600"
                          >
                            <Pencil size={16} />
                          </button>
                        )}
                        {can("order:delete") && (
                          <button
                            onClick={() => setDialog({ kind: "delete", order })}
                            aria-label={`Delete ${order.order_number}`}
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

      {dialog.kind === "create" && customers.data && products.data && (
        <OrderForm
          customers={customers.data}
          products={products.data}
          employees={employees.data}
          priceLocked={priceLocked}
          onSubmit={create}
          onClose={close}
        />
      )}
      {dialog.kind === "edit" && customers.data && products.data && (
        <OrderForm
          order={dialog.order}
          customers={customers.data}
          products={products.data}
          employees={employees.data}
          priceLocked={priceLocked}
          onSubmit={update(dialog.order.id)}
          onClose={close}
        />
      )}
      {dialog.kind === "delete" && (
        <ConfirmDialog
          title="Delete order"
          message={`Delete order ${dialog.order.order_number}? This cannot be undone. Orders with payments cannot be deleted.`}
          confirmLabel="Delete order"
          busy={deleting}
          error={deleteError}
          onConfirm={() => remove(dialog.order)}
          onCancel={close}
        />
      )}
      {viewId && dialog.kind === "none" && (
        <OrderDetails
          id={viewId}
          customers={customers.data ?? []}
          products={products.data ?? []}
          employees={employees.data ?? []}
          onClose={closeView}
          onPaymentsChanged={orders.reload}
        />
      )}
    </div>
  );
}

export default function OrdersPage() {
  return (
    <SessionGate>
      <Suspense fallback={<LoadingState label="Loading orders..." />}>
        <Orders />
      </Suspense>
    </SessionGate>
  );
}
