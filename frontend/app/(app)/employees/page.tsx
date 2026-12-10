"use client";

import { useMemo, useState } from "react";
import { Pencil, Plus, Trash2 } from "lucide-react";

import { useAuth } from "@/components/auth/AuthProvider";
import SessionGate from "@/components/auth/SessionGate";
import EmployeeForm from "@/components/organization/EmployeeForm";
import ConfirmDialog from "@/components/ui/ConfirmDialog";
import ListToolbar from "@/components/ui/ListToolbar";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { useToast } from "@/components/ui/Toast";
import { Button } from "@/components/ui/form";
import { ApiError } from "@/lib/api/client";
import { departmentsApi } from "@/lib/api/departments";
import { employeesApi } from "@/lib/api/employees";
import type { Employee, EmployeeInput } from "@/lib/api/types";
import { formatDate } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";

type Dialog = { kind: "none" } | { kind: "create" } | { kind: "edit"; employee: Employee } | { kind: "delete"; employee: Employee };

function Employees() {
  const toast = useToast();
  const { can } = useAuth();
  const employees = useApiData(employeesApi.list);
  const departments = useApiData(departmentsApi.list);
  const [search, setSearch] = useState("");
  const [departmentFilter, setDepartmentFilter] = useState("");
  const [dialog, setDialog] = useState<Dialog>({ kind: "none" });
  const { pending: deleting, acquire: acquireDelete, release: releaseDelete } = useSubmitLock();
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const term = search.trim().toLowerCase();
  const visible = useMemo(
    () =>
      (employees.data ?? []).filter(
        (e) =>
          (!departmentFilter || e.department_id === departmentFilter) &&
          (!term || `${e.employee_code} ${e.full_name} ${e.email} ${e.job_title ?? ""}`.toLowerCase().includes(term)),
      ),
    [employees.data, departmentFilter, term],
  );

  const close = () => {
    setDialog({ kind: "none" });
    setDeleteError(null);
  };

  const openForm = (next: Dialog) => {
    if (!departments.data) {
      toast.error(departments.error ? "Departments could not be loaded. Refresh and try again." : "Still loading departments...");
      return;
    }
    if (next.kind === "create" && !departments.data.some((d) => d.is_active)) {
      toast.error("Create an active department first.");
      return;
    }
    setDialog(next);
  };

  const create = async (input: EmployeeInput) => {
    const created = await employeesApi.create(input);
    close();
    toast.success(`Employee ${created.full_name} created.`);
    employees.reload();
    departments.reload();
  };

  const update = (id: string) => async (input: EmployeeInput) => {
    const updated = await employeesApi.update(id, input);
    close();
    toast.success(`Employee ${updated.full_name} updated.`);
    employees.reload();
    departments.reload();
  };

  const remove = async (employee: Employee) => {
    if (!acquireDelete()) return;
    setDeleteError(null);
    try {
      await employeesApi.remove(employee.id);
      close();
      toast.success(`Employee ${employee.full_name} deleted.`);
      employees.reload();
      departments.reload();
    } catch (error) {
      setDeleteError(error instanceof ApiError ? error.message : "The employee could not be deleted.");
    } finally {
      releaseDelete();
    }
  };

  const count = employees.data?.length ?? 0;

  return (
    <div className="space-y-6">
      <ListToolbar
        title="Employees"
        subtitle={employees.data ? `${count} employee${count === 1 ? "" : "s"}` : "People and salespeople"}
        search={search}
        onSearch={setSearch}
        searchLabel="Search employees"
        onRefresh={() => {
          employees.reload();
          departments.reload();
        }}
        refreshing={employees.loading || departments.loading}
        actions={
          <>
            <select
              aria-label="Filter by department"
              value={departmentFilter}
              onChange={(e) => setDepartmentFilter(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700"
            >
              <option value="">All departments</option>
              {(departments.data ?? []).map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
            {can("employee:create") && (
              <Button onClick={() => openForm({ kind: "create" })}>
                <Plus size={16} />
                New employee
              </Button>
            )}
          </>
        }
      />

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        {employees.loading && !employees.data ? (
          <LoadingState label="Loading employees..." />
        ) : employees.error && !employees.data ? (
          <ErrorState error={employees.error} onRetry={employees.reload} />
        ) : visible.length === 0 ? (
          term || departmentFilter ? (
            <EmptyState title="No matching employees" description="Try another search or department." />
          ) : (
            <EmptyState
              title="No employees yet"
              description={can("employee:create") ? "Add employees to credit them on orders and set their targets." : "Employees will appear here once they are added."}
            />
          )
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-4">Employee</th>
                  <th className="px-6 py-4">Department</th>
                  <th className="px-6 py-4">Email</th>
                  <th className="px-6 py-4">Hired</th>
                  <th className="px-6 py-4">Status</th>
                  <th className="px-6 py-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((employee) => (
                  <tr key={employee.id} className="hover:bg-slate-50">
                    <td className="px-6 py-4">
                      <p className="text-sm font-semibold text-slate-800">{employee.full_name}</p>
                      <p className="text-xs text-slate-500">
                        {employee.employee_code}
                        {employee.job_title && ` · ${employee.job_title}`}
                      </p>
                    </td>
                    <td className="px-6 py-4 text-sm text-slate-700">{employee.department_name}</td>
                    <td className="px-6 py-4 text-sm text-slate-600">{employee.email}</td>
                    <td className="px-6 py-4 text-sm text-slate-600 whitespace-nowrap">{formatDate(`${employee.hire_date}T00:00:00`)}</td>
                    <td className="px-6 py-4">
                      <span
                        className={`px-3 py-1 rounded-full text-xs font-medium ${
                          employee.is_active ? "bg-green-100 text-green-700" : "bg-slate-200 text-slate-600"
                        }`}
                      >
                        {employee.is_active ? "Active" : "Inactive"}
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      <div className="flex justify-end gap-1">
                        {can("employee:update") && (
                          <button
                            onClick={() => openForm({ kind: "edit", employee })}
                            aria-label={`Edit ${employee.employee_code}`}
                            className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-blue-600"
                          >
                            <Pencil size={16} />
                          </button>
                        )}
                        {can("employee:delete") && (
                          <button
                            onClick={() => setDialog({ kind: "delete", employee })}
                            aria-label={`Delete ${employee.employee_code}`}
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

      {dialog.kind === "create" && departments.data && <EmployeeForm departments={departments.data} onSubmit={create} onClose={close} />}
      {dialog.kind === "edit" && departments.data && (
        <EmployeeForm employee={dialog.employee} departments={departments.data} onSubmit={update(dialog.employee.id)} onClose={close} />
      )}
      {dialog.kind === "delete" && (
        <ConfirmDialog
          title="Delete employee"
          message={`Delete ${dialog.employee.full_name}? This cannot be undone. Employees credited on orders or with sales targets cannot be deleted; deactivate them instead.`}
          confirmLabel="Delete employee"
          busy={deleting}
          error={deleteError}
          onConfirm={() => remove(dialog.employee)}
          onCancel={close}
        />
      )}
    </div>
  );
}

export default function EmployeesPage() {
  return (
    <SessionGate>
      <Employees />
    </SessionGate>
  );
}
