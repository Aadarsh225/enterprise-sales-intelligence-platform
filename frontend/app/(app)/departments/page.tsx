"use client";

import { useMemo, useState } from "react";
import { Pencil, Plus, Trash2 } from "lucide-react";

import { useAuth } from "@/components/auth/AuthProvider";
import SessionGate from "@/components/auth/SessionGate";
import DepartmentForm from "@/components/organization/DepartmentForm";
import ConfirmDialog from "@/components/ui/ConfirmDialog";
import ListToolbar from "@/components/ui/ListToolbar";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { useToast } from "@/components/ui/Toast";
import { Button } from "@/components/ui/form";
import { departmentsApi } from "@/lib/api/departments";
import { ApiError } from "@/lib/api/client";
import type { Department, DepartmentInput } from "@/lib/api/types";
import { formatNumber } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";

type Dialog = { kind: "none" } | { kind: "create" } | { kind: "edit"; department: Department } | { kind: "delete"; department: Department };

// Departments are organization data and follow the employee permissions.
function Departments() {
  const toast = useToast();
  const { can } = useAuth();
  const departments = useApiData(departmentsApi.list);
  const [search, setSearch] = useState("");
  const [dialog, setDialog] = useState<Dialog>({ kind: "none" });
  const { pending: deleting, acquire: acquireDelete, release: releaseDelete } = useSubmitLock();
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const term = search.trim().toLowerCase();
  const visible = useMemo(
    () => (departments.data ?? []).filter((c) => !term || `${c.name} ${c.description ?? ""}`.toLowerCase().includes(term)),
    [departments.data, term],
  );

  const close = () => {
    setDialog({ kind: "none" });
    setDeleteError(null);
  };

  const create = async (input: DepartmentInput) => {
    const created = await departmentsApi.create(input);
    close();
    toast.success(`Department ${created.name} created.`);
    departments.reload();
  };

  const update = (id: string) => async (input: DepartmentInput) => {
    const updated = await departmentsApi.update(id, input);
    close();
    toast.success(`Department ${updated.name} updated.`);
    departments.reload();
  };

  const remove = async (department: Department) => {
    if (!acquireDelete()) return;
    setDeleteError(null);
    try {
      await departmentsApi.remove(department.id);
      close();
      toast.success(`Department ${department.name} deleted.`);
      departments.reload();
    } catch (error) {
      setDeleteError(error instanceof ApiError ? error.message : "The department could not be deleted.");
    } finally {
      releaseDelete();
    }
  };

  return (
    <div className="space-y-6">
      <ListToolbar
        title="Departments"
        subtitle={departments.data ? `${departments.data.length} department${departments.data.length === 1 ? "" : "s"}` : "Teams in your organization"}
        search={search}
        onSearch={setSearch}
        searchLabel="Search departments"
        onRefresh={departments.reload}
        refreshing={departments.loading}
        actions={
          can("employee:create") ? (
            <Button onClick={() => setDialog({ kind: "create" })}>
              <Plus size={16} />
              New department
            </Button>
          ) : undefined
        }
      />

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        {departments.loading && !departments.data ? (
          <LoadingState label="Loading departments..." />
        ) : departments.error && !departments.data ? (
          <ErrorState error={departments.error} onRetry={departments.reload} />
        ) : visible.length === 0 ? (
          term ? (
            <EmptyState title="No matching departments" description={`Nothing matches "${search.trim()}".`} />
          ) : (
            <EmptyState
              title="No departments yet"
              description={can("employee:create") ? "Create departments to organize your employees." : "Departments will appear here once they are added."}
            />
          )
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-4">Name</th>
                  <th className="px-6 py-4">Description</th>
                  <th className="px-6 py-4 text-right">Employees</th>
                  <th className="px-6 py-4">Status</th>
                  <th className="px-6 py-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((department) => (
                  <tr key={department.id} className="hover:bg-slate-50">
                    <td className="px-6 py-4 text-sm font-semibold text-slate-800">{department.name}</td>
                    <td className="px-6 py-4 text-sm text-slate-600">{department.description ?? "—"}</td>
                    <td className="px-6 py-4 text-sm text-slate-800 text-right">{formatNumber(department.employee_count)}</td>
                    <td className="px-6 py-4">
                      <span
                        className={`px-3 py-1 rounded-full text-xs font-medium ${
                          department.is_active ? "bg-green-100 text-green-700" : "bg-slate-200 text-slate-600"
                        }`}
                      >
                        {department.is_active ? "Active" : "Inactive"}
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      <div className="flex justify-end gap-1">
                        {can("employee:update") && (
                          <button
                            onClick={() => setDialog({ kind: "edit", department })}
                            aria-label={`Edit ${department.name}`}
                            className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-blue-600"
                          >
                            <Pencil size={16} />
                          </button>
                        )}
                        {can("employee:delete") && (
                          <button
                            onClick={() => setDialog({ kind: "delete", department })}
                            aria-label={`Delete ${department.name}`}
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

      {dialog.kind === "create" && <DepartmentForm onSubmit={create} onClose={close} />}
      {dialog.kind === "edit" && <DepartmentForm department={dialog.department} onSubmit={update(dialog.department.id)} onClose={close} />}
      {dialog.kind === "delete" && (
        <ConfirmDialog
          title="Delete department"
          message={`Delete ${dialog.department.name}? This cannot be undone. Departments with employees or sales targets cannot be deleted; deactivate them instead.`}
          confirmLabel="Delete department"
          busy={deleting}
          error={deleteError}
          onConfirm={() => remove(dialog.department)}
          onCancel={close}
        />
      )}
    </div>
  );
}

export default function DepartmentsPage() {
  return (
    <SessionGate>
      <Departments />
    </SessionGate>
  );
}
