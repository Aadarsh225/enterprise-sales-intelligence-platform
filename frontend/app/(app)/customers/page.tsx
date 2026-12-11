"use client";

import { useCallback, useState } from "react";
import { Eye, Pencil, Plus, Trash2 } from "lucide-react";

import { useAuth } from "@/components/auth/AuthProvider";
import SessionGate from "@/components/auth/SessionGate";
import CustomerDetails from "@/components/customers/CustomerDetails";
import CustomerForm from "@/components/customers/CustomerForm";
import ConfirmDialog from "@/components/ui/ConfirmDialog";
import ListToolbar from "@/components/ui/ListToolbar";
import Pager from "@/components/ui/Pager";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { useToast } from "@/components/ui/Toast";
import { Button } from "@/components/ui/form";
import { ApiError } from "@/lib/api/client";
import { customersApi } from "@/lib/api/customers";
import type { Customer, CustomerInput } from "@/lib/api/types";
import { customerName } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";
import { useDebouncedValue } from "@/lib/hooks/useDebouncedValue";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";

type Dialog =
  | { kind: "none" }
  | { kind: "create" }
  | { kind: "edit"; customer: Customer }
  | { kind: "view"; customer: Customer }
  | { kind: "delete"; customer: Customer };

const PAGE_SIZE = 25;

function Customers() {
  const toast = useToast();
  const { can } = useAuth();
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  // Searching and paging run on the server, newest customers first.
  const term = useDebouncedValue(search.trim());
  const loader = useCallback(
    (signal: AbortSignal) => customersApi.page({ search: term, sort: "newest", limit: PAGE_SIZE, offset }, signal),
    [term, offset],
  );
  const customers = useApiData(loader);
  const [dialog, setDialog] = useState<Dialog>({ kind: "none" });
  const { pending: deleting, acquire: acquireDelete, release: releaseDelete } = useSubmitLock();
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const visible = customers.data?.items ?? [];
  const total = customers.data?.total ?? 0;
  const onSearch = (value: string) => {
    setSearch(value);
    setOffset(0);
  };
  const close = () => {
    setDialog({ kind: "none" });
    setDeleteError(null);
  };

  const create = async (input: CustomerInput) => {
    const created = await customersApi.create(input);
    close();
    toast.success(`Customer ${created.customer_code} created.`);
    if (offset === 0) customers.reload();
    else setOffset(0);
  };

  const update = (id: string) => async (input: CustomerInput) => {
    const updated = await customersApi.update(id, input);
    close();
    toast.success(`Customer ${updated.customer_code} updated.`);
    customers.reload();
  };

  const remove = async (customer: Customer) => {
    if (!acquireDelete()) return;
    setDeleteError(null);
    try {
      await customersApi.remove(customer.id);
      close();
      toast.success(`Customer ${customer.customer_code} deleted.`);
      // Step back when the last row of a later page was removed.
      if (visible.length === 1 && offset > 0) setOffset(Math.max(0, offset - PAGE_SIZE));
      else customers.reload();
    } catch (error) {
      setDeleteError(error instanceof ApiError ? error.message : "The customer could not be deleted.");
    } finally {
      releaseDelete();
    }
  };

  return (
    <div className="space-y-6">
      <ListToolbar
        title="Customers"
        subtitle={customers.data ? `${total} customer${total === 1 ? "" : "s"}${term ? " found" : ""}` : "Customer records"}
        search={search}
        onSearch={onSearch}
        searchLabel="Search customers"
        onRefresh={customers.reload}
        refreshing={customers.loading}
        actions={
          can("customer:create") ? (
            <Button onClick={() => setDialog({ kind: "create" })}>
              <Plus size={16} />
              New customer
            </Button>
          ) : undefined
        }
      />

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        {customers.loading && !customers.data ? (
          <LoadingState label="Loading customers..." />
        ) : customers.error && !customers.data ? (
          <ErrorState error={customers.error} onRetry={customers.reload} />
        ) : visible.length === 0 ? (
          term ? (
            <EmptyState title="No matching customers" description={`Nothing matches "${term}".`} />
          ) : (
            <EmptyState
              title="No customers yet"
              description={can("customer:create") ? "Create your first customer to get started." : "Customers will appear here once they are added."}
            />
          )
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-4">Code</th>
                  <th className="px-6 py-4">Name</th>
                  <th className="px-6 py-4">Type</th>
                  <th className="px-6 py-4">Email</th>
                  <th className="px-6 py-4">Phone</th>
                  <th className="px-6 py-4">Status</th>
                  <th className="px-6 py-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((customer) => (
                  <tr key={customer.id} className="hover:bg-slate-50">
                    <td className="px-6 py-4 text-sm font-semibold text-slate-800">{customer.customer_code}</td>
                    <td className="px-6 py-4 text-sm text-slate-700">{customerName(customer)}</td>
                    <td className="px-6 py-4 text-sm text-slate-600">{customer.customer_type === "BUSINESS" ? "Business" : "Individual"}</td>
                    <td className="px-6 py-4 text-sm text-slate-600">{customer.email ?? "—"}</td>
                    <td className="px-6 py-4 text-sm text-slate-600">{customer.phone ?? "—"}</td>
                    <td className="px-6 py-4">
                      <span
                        className={`px-3 py-1 rounded-full text-xs font-medium ${
                          customer.is_active ? "bg-green-100 text-green-700" : "bg-slate-200 text-slate-600"
                        }`}
                      >
                        {customer.is_active ? "Active" : "Inactive"}
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      <div className="flex justify-end gap-1">
                        <button
                          onClick={() => setDialog({ kind: "view", customer })}
                          aria-label={`View ${customer.customer_code}`}
                          className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-blue-600"
                        >
                          <Eye size={16} />
                        </button>
                        {can("customer:update") && (
                          <button
                            onClick={() => setDialog({ kind: "edit", customer })}
                            aria-label={`Edit ${customer.customer_code}`}
                            className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-blue-600"
                          >
                            <Pencil size={16} />
                          </button>
                        )}
                        {can("customer:delete") && (
                          <button
                            onClick={() => setDialog({ kind: "delete", customer })}
                            aria-label={`Delete ${customer.customer_code}`}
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

      {customers.data && (
        <Pager
          label="Customers"
          // The range describes the rows on screen, so it follows the loaded page,
          // not the page being requested.
          offset={customers.data.offset}
          limit={PAGE_SIZE}
          total={total}
          busy={customers.loading || customers.data.offset !== offset}
          onChange={setOffset}
        />
      )}

      {dialog.kind === "create" && <CustomerForm onSubmit={create} onClose={close} />}
      {dialog.kind === "edit" && <CustomerForm customer={dialog.customer} onSubmit={update(dialog.customer.id)} onClose={close} />}
      {dialog.kind === "view" && <CustomerDetails id={dialog.customer.id} onClose={close} />}
      {dialog.kind === "delete" && (
        <ConfirmDialog
          title="Delete customer"
          message={`Delete ${customerName(dialog.customer)} (${dialog.customer.customer_code})? This cannot be undone. Customers with orders cannot be deleted.`}
          confirmLabel="Delete customer"
          busy={deleting}
          error={deleteError}
          onConfirm={() => remove(dialog.customer)}
          onCancel={close}
        />
      )}
    </div>
  );
}

export default function CustomersPage() {
  return (
    <SessionGate>
      <Customers />
    </SessionGate>
  );
}
