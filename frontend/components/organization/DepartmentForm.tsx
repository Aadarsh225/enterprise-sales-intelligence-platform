"use client";

import { useState, type FormEvent } from "react";
import { Loader2 } from "lucide-react";

import Modal from "@/components/ui/Modal";
import { Button, Field, FormError, inputClass, optional } from "@/components/ui/form";
import { ApiError } from "@/lib/api/client";
import type { Department, DepartmentInput } from "@/lib/api/types";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";

interface Values {
  name: string;
  description: string;
  is_active: boolean;
}

type Errors = Partial<Record<keyof Values, string>>;

/** Mirrors the backend's DepartmentCreate schema. */
function validate(v: Values): Errors {
  const errors: Errors = {};
  const name = v.name.trim();
  if (!name) errors.name = "Name is required.";
  else if (name.length < 2 || name.length > 100) errors.name = "Use 2 to 100 characters.";
  if (v.description.trim().length > 255) errors.description = "At most 255 characters.";
  return errors;
}

interface DepartmentFormProps {
  department?: Department;
  onSubmit: (input: DepartmentInput) => Promise<void>;
  onClose: () => void;
}

export default function DepartmentForm({ department, onSubmit, onClose }: DepartmentFormProps) {
  const [values, setValues] = useState<Values>({
    name: department?.name ?? "",
    description: department?.description ?? "",
    is_active: department?.is_active ?? true,
  });
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const { pending: submitting, acquire, release } = useSubmitLock();
  const editing = Boolean(department);

  const set = <K extends keyof Values>(key: K, value: Values[K]) => {
    setValues((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, [key]: undefined }));
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const found = validate(values);
    setErrors(found);
    setFormError(null);
    if (Object.keys(found).length > 0) return;

    if (!acquire()) return;
    try {
      await onSubmit({ name: values.name.trim(), description: optional(values.description), is_active: values.is_active });
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.status === 409) setErrors({ name: error.message });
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

  return (
    <Modal title={editing ? "Edit department" : "New department"} description={department?.name} onClose={onClose} locked={submitting}>
      <form onSubmit={handleSubmit} noValidate>
        <FormError message={formError} />
        <div className="space-y-4">
          <Field id="department-name" label="Name" required error={errors.name} hint="2 to 100 characters, unique">
            <input
              id="department-name"
              value={values.name}
              onChange={(e) => set("name", e.target.value)}
              maxLength={100}
              disabled={submitting}
              aria-invalid={Boolean(errors.name)}
              aria-describedby="department-name-msg"
              className={inputClass(Boolean(errors.name))}
            />
          </Field>
          <Field id="department-description" label="Description" error={errors.description}>
            <textarea
              id="department-description"
              rows={3}
              value={values.description}
              onChange={(e) => set("description", e.target.value)}
              maxLength={255}
              disabled={submitting}
              aria-invalid={Boolean(errors.description)}
              aria-describedby="department-description-msg"
              className={inputClass(Boolean(errors.description))}
            />
          </Field>
          <label className="inline-flex items-center gap-2 text-sm text-slate-700">
            <input
              id="department-is_active"
              type="checkbox"
              checked={values.is_active}
              onChange={(e) => set("is_active", e.target.checked)}
              disabled={submitting}
              className="h-4 w-4 rounded border-slate-300"
            />
            Active (can receive new employees)
          </label>
        </div>

        <div className="flex justify-end gap-3 mt-6">
          <Button variant="secondary" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" disabled={submitting}>
            {submitting && <Loader2 size={16} className="animate-spin" />}
            {submitting ? "Saving..." : editing ? "Save changes" : "Create department"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
