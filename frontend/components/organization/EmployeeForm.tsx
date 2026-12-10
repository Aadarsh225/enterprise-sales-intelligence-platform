"use client";

import { useState, type FormEvent } from "react";
import { Loader2 } from "lucide-react";

import Modal from "@/components/ui/Modal";
import { Button, EMAIL_PATTERN, Field, FormError, inputClass, optional } from "@/components/ui/form";
import { ApiError } from "@/lib/api/client";
import type { Department, Employee, EmployeeInput } from "@/lib/api/types";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";

interface Values {
  employee_code: string;
  department_id: string;
  first_name: string;
  last_name: string;
  email: string;
  phone: string;
  job_title: string;
  hire_date: string;
  is_active: boolean;
}

type Errors = Partial<Record<keyof Values, string>>;

/** Today in the browser's time zone, as YYYY-MM-DD. */
function today(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

/** Mirrors the backend's EmployeeCreate schema. */
function validate(v: Values, departmentIds: Set<string>): Errors {
  const errors: Errors = {};
  const code = v.employee_code.trim();
  if (!code) errors.employee_code = "Employee code is required.";
  else if (code.length < 3 || code.length > 30) errors.employee_code = "Use 3 to 30 characters.";
  if (!departmentIds.has(v.department_id)) errors.department_id = "Select a department from the list.";
  if (!v.first_name.trim()) errors.first_name = "First name is required.";
  if (!v.last_name.trim()) errors.last_name = "Last name is required.";
  const email = v.email.trim();
  if (!email) errors.email = "Email is required.";
  else if (!EMAIL_PATTERN.test(email) || email.length > 255) errors.email = "Enter a valid email address.";
  if (v.phone.trim().length > 30) errors.phone = "At most 30 characters.";
  if (v.job_title.trim().length > 100) errors.job_title = "At most 100 characters.";
  if (!/^\d{4}-\d{2}-\d{2}$/.test(v.hire_date)) errors.hire_date = "Hire date is required.";
  else if (v.hire_date > today()) errors.hire_date = "Hire date cannot be in the future.";
  return errors;
}

interface EmployeeFormProps {
  employee?: Employee;
  departments: Department[];
  onSubmit: (input: EmployeeInput) => Promise<void>;
  onClose: () => void;
}

export default function EmployeeForm({ employee, departments, onSubmit, onClose }: EmployeeFormProps) {
  const [values, setValues] = useState<Values>({
    employee_code: employee?.employee_code ?? "",
    department_id: employee?.department_id ?? "",
    first_name: employee?.first_name ?? "",
    last_name: employee?.last_name ?? "",
    email: employee?.email ?? "",
    phone: employee?.phone ?? "",
    job_title: employee?.job_title ?? "",
    hire_date: employee?.hire_date ?? today(),
    is_active: employee?.is_active ?? true,
  });
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const { pending: submitting, acquire, release } = useSubmitLock();
  const editing = Boolean(employee);

  // Active departments, plus the employee's current one even if it was deactivated.
  const selectable = departments.filter((d) => d.is_active || d.id === employee?.department_id);

  const set = <K extends keyof Values>(key: K, value: Values[K]) => {
    setValues((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, [key]: undefined }));
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const found = validate(values, new Set(selectable.map((d) => d.id)));
    setErrors(found);
    setFormError(null);
    if (Object.keys(found).length > 0) return;

    if (!acquire()) return;
    try {
      await onSubmit({
        employee_code: values.employee_code.trim(),
        department_id: values.department_id,
        first_name: values.first_name.trim(),
        last_name: values.last_name.trim(),
        email: values.email.trim(),
        phone: optional(values.phone),
        job_title: optional(values.job_title),
        hire_date: values.hire_date,
        is_active: values.is_active,
      });
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.status === 409 && /code/i.test(error.message)) setErrors({ employee_code: error.message });
        else if (error.status === 409 && /email/i.test(error.message)) setErrors({ email: error.message });
        else if (/department/i.test(error.message) && error.status !== 422) setErrors({ department_id: error.message });
        else if (error.status === 422 && Object.keys(error.fieldErrors).length > 0) {
          setErrors(error.fieldErrors as Errors);
          setFormError(error.message);
        } else setFormError(error.message);
      } else {
        setFormError("Something went wrong. Please try again.");
      }
      release();
    }
  };

  const text = (key: "employee_code" | "first_name" | "last_name" | "email" | "phone" | "job_title", label: string, max: number, required = false, hint?: string) => (
    <Field id={`employee-${key}`} label={label} required={required} error={errors[key]} hint={hint}>
      <input
        id={`employee-${key}`}
        type={key === "email" ? "email" : "text"}
        value={values[key]}
        onChange={(e) => set(key, e.target.value)}
        maxLength={max}
        disabled={submitting}
        aria-invalid={Boolean(errors[key])}
        aria-describedby={`employee-${key}-msg`}
        className={inputClass(Boolean(errors[key]))}
      />
    </Field>
  );

  return (
    <Modal title={editing ? "Edit employee" : "New employee"} description={employee?.full_name} onClose={onClose} locked={submitting} size="lg">
      <form onSubmit={handleSubmit} noValidate>
        <FormError message={formError} />
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          {text("employee_code", "Employee code", 30, true, "3 to 30 characters, unique")}
          <Field id="employee-department_id" label="Department" required error={errors.department_id}>
            <select
              id="employee-department_id"
              value={values.department_id}
              onChange={(e) => set("department_id", e.target.value)}
              disabled={submitting}
              aria-invalid={Boolean(errors.department_id)}
              aria-describedby="employee-department_id-msg"
              className={inputClass(Boolean(errors.department_id))}
            >
              <option value="">Select a department...</option>
              {selectable.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                  {!d.is_active && " (inactive)"}
                </option>
              ))}
            </select>
          </Field>
          {text("first_name", "First name", 100, true)}
          {text("last_name", "Last name", 100, true)}
          {text("email", "Email", 255, true, "Unique per employee")}
          {text("phone", "Phone", 30)}
          {text("job_title", "Job title", 100)}
          <Field id="employee-hire_date" label="Hire date" required error={errors.hire_date}>
            <input
              id="employee-hire_date"
              type="date"
              value={values.hire_date}
              max={today()}
              onChange={(e) => set("hire_date", e.target.value)}
              disabled={submitting}
              aria-invalid={Boolean(errors.hire_date)}
              aria-describedby="employee-hire_date-msg"
              className={inputClass(Boolean(errors.hire_date))}
            />
          </Field>
        </div>
        <label className="mt-4 inline-flex items-center gap-2 text-sm text-slate-700">
          <input
            id="employee-is_active"
            type="checkbox"
            checked={values.is_active}
            onChange={(e) => set("is_active", e.target.checked)}
            disabled={submitting}
            className="h-4 w-4 rounded border-slate-300"
          />
          Active (can be chosen as a salesperson)
        </label>

        <div className="flex justify-end gap-3 mt-6">
          <Button variant="secondary" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" disabled={submitting}>
            {submitting && <Loader2 size={16} className="animate-spin" />}
            {submitting ? "Saving..." : editing ? "Save changes" : "Create employee"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
