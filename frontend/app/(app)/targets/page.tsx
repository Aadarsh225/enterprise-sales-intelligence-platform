"use client";

import { useMemo, useState } from "react";
import { Pencil, Plus, Trash2 } from "lucide-react";

import { useAuth } from "@/components/auth/AuthProvider";
import SessionGate from "@/components/auth/SessionGate";
import SalesTargetForm from "@/components/organization/SalesTargetForm";
import ConfirmDialog from "@/components/ui/ConfirmDialog";
import ListToolbar from "@/components/ui/ListToolbar";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { useToast } from "@/components/ui/Toast";
import { Button } from "@/components/ui/form";
import { ApiError } from "@/lib/api/client";
import { departmentsApi } from "@/lib/api/departments";
import { employeesApi } from "@/lib/api/employees";
import { salesTargetsApi } from "@/lib/api/sales-targets";
import type { SalesTarget, SalesTargetInput } from "@/lib/api/types";
import { formatCurrency, formatNumber } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";

type Dialog = { kind: "none" } | { kind: "create" } | { kind: "edit"; target: SalesTarget } | { kind: "delete"; target: SalesTarget };

const monthFormat = new Intl.DateTimeFormat("en-US", { month: "short", year: "numeric" });
const formatMonth = (period: string) => monthFormat.format(new Date(`${period}T00:00:00`));
const ownerOf = (t: SalesTarget) => t.employee_name ?? t.department_name ?? "—";

function Targets() {
  const toast = useToast();
  const { can } = useAuth();
  const targets = useApiData(salesTargetsApi.list);
  const employees = useApiData(employeesApi.list);
  const departments = useApiData(departmentsApi.list);
  const [month, setMonth] = useState("");
  const [search, setSearch] = useState("");
  const [dialog, setDialog] = useState<Dialog>({ kind: "none" });
  const { pending: deleting, acquire: acquireDelete, release: releaseDelete } = useSubmitLock();
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const term = search.trim().toLowerCase();
  const visible = useMemo(
    () =>
      (targets.data ?? []).filter(
        (t) => (!month || t.target_period.startsWith(month)) && (!term || ownerOf(t).toLowerCase().includes(term)),
      ),
    [targets.data, month, term],
  );

  const reloadAll = () => {
    targets.reload();
    employees.reload();
    departments.reload();
  };

  const close = () => {
    setDialog({ kind: "none" });
    setDeleteError(null);
  };

  const openForm = (next: Dialog) => {
    if (!employees.data || !departments.data) {
      toast.error(employees.error ?? departments.error ? "Employees and departments could not be loaded. Refresh and try again." : "Still loading employees and departments...");
      return;
    }
    setDialog(next);
  };

  const create = async (input: SalesTargetInput) => {
    const created = await salesTargetsApi.create(input);
    close();
    toast.success(`Target of ${formatCurrency(created.target_amount)} set for ${ownerOf(created)} in ${formatMonth(created.target_period)}.`);
    targets.reload();
  };

  const update = (id: string) => async (input: SalesTargetInput) => {
    const updated = await salesTargetsApi.update(id, input);
    close();
    toast.success(`Target for ${ownerOf(updated)} in ${formatMonth(updated.target_period)} updated.`);
    targets.reload();
  };

  const remove = async (target: SalesTarget) => {
    if (!acquireDelete()) return;
    setDeleteError(null);
    try {
      await salesTargetsApi.remove(target.id);
      close();
      toast.success(`Target for ${ownerOf(target)} in ${formatMonth(target.target_period)} deleted.`);
      targets.reload();
    } catch (error) {
      setDeleteError(error instanceof ApiError ? error.message : "The target could not be deleted.");
    } finally {
      releaseDelete();
    }
  };

  const count = targets.data?.length ?? 0;

  return (
    <div className="space-y-6">
      <ListToolbar
        title="Sales targets"
        subtitle={targets.data ? `${count} target${count === 1 ? "" : "s"} · progress from non-cancelled orders credited to the salesperson` : "Monthly targets"}
        search={search}
        onSearch={setSearch}
        searchLabel="Search targets"
        onRefresh={reloadAll}
        refreshing={targets.loading}
        actions={
          <>
            <input
              type="month"
              aria-label="Filter by month"
              value={month}
              onChange={(e) => setMonth(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700"
            />
            {can("target:create") && (
              <Button onClick={() => openForm({ kind: "create" })}>
                <Plus size={16} />
                New target
              </Button>
            )}
          </>
        }
      />

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        {targets.loading && !targets.data ? (
          <LoadingState label="Loading targets..." />
        ) : targets.error && !targets.data ? (
          <ErrorState error={targets.error} onRetry={targets.reload} />
        ) : visible.length === 0 ? (
          term || month ? (
            <EmptyState title="No matching targets" description="Try another month or search." />
          ) : (
            <EmptyState
              title="No sales targets yet"
              description={can("target:create") ? "Set monthly targets for employees or departments." : "Targets will appear here once they are set."}
            />
          )
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-4">Owner</th>
                  <th className="px-6 py-4">Month</th>
                  <th className="px-6 py-4 text-right">Target</th>
                  <th className="px-6 py-4 text-right">Achieved</th>
                  <th className="px-6 py-4">Progress</th>
                  <th className="px-6 py-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((target) => {
                  const label = `${ownerOf(target)} ${target.target_period.slice(0, 7)}`;
                  const width = Math.min(target.progress_percent, 100);
                  return (
                    <tr key={target.id} className="hover:bg-slate-50" data-testid="target-row">
                      <td className="px-6 py-4">
                        <p className="text-sm font-semibold text-slate-800">{ownerOf(target)}</p>
                        <p className="text-xs text-slate-500">{target.employee_id ? "Employee" : "Department"}</p>
                      </td>
                      <td className="px-6 py-4 text-sm text-slate-700 whitespace-nowrap">{formatMonth(target.target_period)}</td>
                      <td className="px-6 py-4 text-sm text-slate-800 text-right">{formatCurrency(target.target_amount)}</td>
                      <td className="px-6 py-4 text-sm text-slate-800 text-right">
                        {formatCurrency(target.achieved_amount)}
                        <p className="text-xs text-slate-500">
                          {formatNumber(target.order_count)} order{target.order_count === 1 ? "" : "s"}
                        </p>
                      </td>
                      <td className="px-6 py-4 min-w-40">
                        <div
                          className="h-2 rounded-full bg-slate-100"
                          role="progressbar"
                          aria-label={`Progress ${label}`}
                          aria-valuemin={0}
                          aria-valuemax={100}
                          aria-valuenow={width}
                        >
                          <div className={`h-2 rounded-full ${width >= 100 ? "bg-green-500" : "bg-blue-500"}`} style={{ width: `${width}%` }} />
                        </div>
                        <p className="mt-1 text-xs text-slate-600">{target.progress_percent.toFixed(1)}%</p>
                      </td>
                      <td className="px-6 py-4">
                        <div className="flex justify-end gap-1">
                          {can("target:update") && (
                            <button
                              onClick={() => openForm({ kind: "edit", target })}
                              aria-label={`Edit ${label}`}
                              className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-blue-600"
                            >
                              <Pencil size={16} />
                            </button>
                          )}
                          {can("target:delete") && (
                            <button
                              onClick={() => setDialog({ kind: "delete", target })}
                              aria-label={`Delete ${label}`}
                              className="p-2 rounded-lg text-slate-500 hover:bg-red-50 hover:text-red-600"
                            >
                              <Trash2 size={16} />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {dialog.kind === "create" && employees.data && departments.data && (
        <SalesTargetForm employees={employees.data} departments={departments.data} onSubmit={create} onClose={close} />
      )}
      {dialog.kind === "edit" && employees.data && departments.data && (
        <SalesTargetForm
          target={dialog.target}
          employees={employees.data}
          departments={departments.data}
          onSubmit={update(dialog.target.id)}
          onClose={close}
        />
      )}
      {dialog.kind === "delete" && (
        <ConfirmDialog
          title="Delete sales target"
          message={`Delete the ${formatMonth(dialog.target.target_period)} target for ${ownerOf(dialog.target)}? This cannot be undone.`}
          confirmLabel="Delete target"
          busy={deleting}
          error={deleteError}
          onConfirm={() => remove(dialog.target)}
          onCancel={close}
        />
      )}
    </div>
  );
}

export default function TargetsPage() {
  return (
    <SessionGate>
      <Targets />
    </SessionGate>
  );
}
