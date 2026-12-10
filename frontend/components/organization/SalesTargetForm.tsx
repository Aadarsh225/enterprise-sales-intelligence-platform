"use client";

import { useState, type FormEvent } from "react";
import { Loader2 } from "lucide-react";

import Modal from "@/components/ui/Modal";
import { Button, Field, FormError, inputClass } from "@/components/ui/form";
import { ApiError } from "@/lib/api/client";
import type { Department, Employee, SalesTarget, SalesTargetInput } from "@/lib/api/types";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";

/** Positive amount with at most two decimals (NUMERIC(14,2)). */
const TARGET_PATTERN = /^\d{1,12}(\.\d{1,2})?$/;

type OwnerKind = "employee" | "department";

interface Values {
  owner_kind: OwnerKind;
  owner_id: string;
  month: string; // YYYY-MM
  amount: string;
}

type Errors = Partial<Record<keyof Values, string>>;

export function currentMonth(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

function validate(v: Values, ownerIds: Set<string>): Errors {
  const errors: Errors = {};
  if (!ownerIds.has(v.owner_id)) errors.owner_id = `Select ${v.owner_kind === "employee" ? "an employee" : "a department"} from the list.`;
  if (!/^\d{4}-\d{2}$/.test(v.month)) errors.month = "Choose a month.";
  const amount = v.amount.trim();
  if (!amount) errors.amount = "Target amount is required.";
  else if (!TARGET_PATTERN.test(amount) || Number(amount) <= 0) errors.amount = "Enter a positive amount with at most 2 decimals.";
  return errors;
}

interface SalesTargetFormProps {
  target?: SalesTarget;
  employees: Employee[];
  departments: Department[];
  onSubmit: (input: SalesTargetInput) => Promise<void>;
  onClose: () => void;
}

export default function SalesTargetForm({ target, employees, departments, onSubmit, onClose }: SalesTargetFormProps) {
  const [values, setValues] = useState<Values>({
    owner_kind: target?.department_id ? "department" : "employee",
    owner_id: target?.employee_id ?? target?.department_id ?? "",
    month: target ? target.target_period.slice(0, 7) : currentMonth(),
    amount: target ? target.target_amount.toFixed(2) : "",
  });
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const { pending: submitting, acquire, release } = useSubmitLock();
  const editing = Boolean(target);

  // Active owners, plus the target's current owner even if it was deactivated.
  const owners =
    values.owner_kind === "employee"
      ? employees.filter((e) => e.is_active || e.id === target?.employee_id).map((e) => ({ id: e.id, label: `${e.full_name} (${e.employee_code})` }))
      : departments.filter((d) => d.is_active || d.id === target?.department_id).map((d) => ({ id: d.id, label: d.name }));

  const set = <K extends keyof Values>(key: K, value: Values[K]) => {
    setValues((current) => ({ ...current, [key]: value, ...(key === "owner_kind" ? { owner_id: "" } : {}) }));
    setErrors((current) => ({ ...current, [key]: undefined }));
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const found = validate(values, new Set(owners.map((o) => o.id)));
    setErrors(found);
    setFormError(null);
    if (Object.keys(found).length > 0) return;

    if (!acquire()) return;
    try {
      await onSubmit({
        employee_id: values.owner_kind === "employee" ? values.owner_id : null,
        department_id: values.owner_kind === "department" ? values.owner_id : null,
        target_period: `${values.month}-01`,
        target_amount: values.amount.trim(),
      });
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.status === 409) setErrors({ month: error.message });
        else if (error.status === 404) setErrors({ owner_id: error.message });
        else if (error.status === 422 && Object.keys(error.fieldErrors).length > 0) {
          setErrors({ amount: error.fieldErrors.target_amount, month: error.fieldErrors.target_period });
          setFormError(error.message);
        } else setFormError(error.message);
      } else {
        setFormError("Something went wrong. Please try again.");
      }
      release();
    }
  };

  return (
    <Modal title={editing ? "Edit sales target" : "New sales target"} onClose={onClose} locked={submitting}>
      <form onSubmit={handleSubmit} noValidate>
        <FormError message={formError} />
        <div className="space-y-4">
          <fieldset>
            <legend className="text-sm font-medium text-slate-700">Target for</legend>
            <div className="mt-1 flex gap-4 text-sm text-slate-700">
              {(["employee", "department"] as const).map((kind) => (
                <label key={kind} className="inline-flex items-center gap-2">
                  <input
                    type="radio"
                    name="owner_kind"
                    id={`target-owner-${kind}`}
                    checked={values.owner_kind === kind}
                    onChange={() => set("owner_kind", kind)}
                    disabled={submitting}
                  />
                  {kind === "employee" ? "An employee" : "A department"}
                </label>
              ))}
            </div>
          </fieldset>
          <Field id="target-owner" label={values.owner_kind === "employee" ? "Employee" : "Department"} required error={errors.owner_id}>
            <select
              id="target-owner"
              value={values.owner_id}
              onChange={(e) => set("owner_id", e.target.value)}
              disabled={submitting}
              aria-invalid={Boolean(errors.owner_id)}
              aria-describedby="target-owner-msg"
              className={inputClass(Boolean(errors.owner_id))}
            >
              <option value="">Select...</option>
              {owners.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.label}
                </option>
              ))}
            </select>
          </Field>
          <Field id="target-month" label="Month" required error={errors.month} hint="One target per owner and month.">
            <input
              id="target-month"
              type="month"
              value={values.month}
              onChange={(e) => set("month", e.target.value)}
              disabled={submitting}
              aria-invalid={Boolean(errors.month)}
              aria-describedby="target-month-msg"
              className={inputClass(Boolean(errors.month))}
            />
          </Field>
          <Field id="target-amount" label="Target amount" required error={errors.amount} hint="Order value to reach in the month.">
            <input
              id="target-amount"
              inputMode="decimal"
              value={values.amount}
              onChange={(e) => set("amount", e.target.value)}
              disabled={submitting}
              aria-invalid={Boolean(errors.amount)}
              aria-describedby="target-amount-msg"
              className={inputClass(Boolean(errors.amount))}
            />
          </Field>
        </div>
        <div className="flex justify-end gap-3 mt-6">
          <Button variant="secondary" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" disabled={submitting}>
            {submitting && <Loader2 size={16} className="animate-spin" />}
            {submitting ? "Saving..." : editing ? "Save changes" : "Create target"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
