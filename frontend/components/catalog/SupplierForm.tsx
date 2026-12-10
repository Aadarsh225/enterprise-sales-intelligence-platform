"use client";

import { useState, type FormEvent } from "react";
import { Loader2 } from "lucide-react";

import Modal from "@/components/ui/Modal";
import { Button, EMAIL_PATTERN, Field, FormError, inputClass, optional } from "@/components/ui/form";
import { ApiError } from "@/lib/api/client";
import type { Supplier, SupplierInput } from "@/lib/api/types";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";

type TextField = "supplier_code" | "name" | "email" | "phone" | "address" | "city" | "country";
type Values = Record<TextField, string> & { is_active: boolean };
type Errors = Partial<Record<TextField, string>>;

const LIMITS: Record<TextField, number> = {
  supplier_code: 30,
  name: 200,
  email: 255,
  phone: 30,
  address: 255,
  city: 100,
  country: 100,
};

/** Mirrors the backend's SupplierCreate schema. */
function validate(v: Values): Errors {
  const errors: Errors = {};
  const code = v.supplier_code.trim();
  if (!code) errors.supplier_code = "Supplier code is required.";
  else if (code.length < 3) errors.supplier_code = "Use 3 to 30 characters.";
  const name = v.name.trim();
  if (!name) errors.name = "Name is required.";
  else if (name.length < 2) errors.name = "Use at least 2 characters.";
  if (v.email.trim() && !EMAIL_PATTERN.test(v.email.trim())) errors.email = "Enter a valid email address.";
  for (const key of Object.keys(LIMITS) as TextField[]) {
    if (!errors[key] && v[key].trim().length > LIMITS[key]) errors[key] = `At most ${LIMITS[key]} characters.`;
  }
  return errors;
}

function toInput(v: Values): SupplierInput {
  return {
    supplier_code: v.supplier_code.trim(),
    name: v.name.trim(),
    email: optional(v.email),
    phone: optional(v.phone),
    address: optional(v.address),
    city: optional(v.city),
    country: optional(v.country),
    is_active: v.is_active,
  };
}

interface SupplierFormProps {
  supplier?: Supplier;
  onSubmit: (input: SupplierInput) => Promise<void>;
  onClose: () => void;
}

export default function SupplierForm({ supplier, onSubmit, onClose }: SupplierFormProps) {
  const [values, setValues] = useState<Values>({
    supplier_code: supplier?.supplier_code ?? "",
    name: supplier?.name ?? "",
    email: supplier?.email ?? "",
    phone: supplier?.phone ?? "",
    address: supplier?.address ?? "",
    city: supplier?.city ?? "",
    country: supplier?.country ?? "",
    is_active: supplier?.is_active ?? true,
  });
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const { pending: submitting, acquire, release } = useSubmitLock();
  const editing = Boolean(supplier);

  const set = (key: TextField, value: string) => {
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
      await onSubmit(toInput(values));
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.status === 409) setErrors({ supplier_code: error.message });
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

  const input = (key: TextField, label: string, extra: { required?: boolean; hint?: string; type?: string; className?: string } = {}) => (
    <Field id={`supplier-${key}`} label={label} required={extra.required} error={errors[key]} hint={extra.hint} className={extra.className}>
      <input
        id={`supplier-${key}`}
        type={extra.type ?? "text"}
        value={values[key]}
        onChange={(e) => set(key, e.target.value)}
        maxLength={LIMITS[key]}
        disabled={submitting}
        aria-invalid={Boolean(errors[key])}
        aria-describedby={`supplier-${key}-msg`}
        className={inputClass(Boolean(errors[key]))}
      />
    </Field>
  );

  return (
    <Modal
      title={editing ? "Edit supplier" : "New supplier"}
      description={editing ? supplier?.supplier_code : "Add a supplier to the catalogue."}
      onClose={onClose}
      locked={submitting}
      size="lg"
    >
      <form onSubmit={handleSubmit} noValidate>
        <FormError message={formError} />
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          {input("supplier_code", "Supplier code", { required: true, hint: "3 to 30 characters, unique" })}
          {input("name", "Name", { required: true })}
          {input("email", "Email", { type: "email" })}
          {input("phone", "Phone", { type: "tel" })}
          {input("address", "Address", { className: "sm:col-span-2" })}
          {input("city", "City")}
          {input("country", "Country")}
          <label className="inline-flex items-center gap-2 text-sm text-slate-700 sm:col-span-2">
            <input
              id="supplier-is_active"
              type="checkbox"
              checked={values.is_active}
              onChange={(e) => setValues((current) => ({ ...current, is_active: e.target.checked }))}
              disabled={submitting}
              className="h-4 w-4 rounded border-slate-300"
            />
            Active (can be assigned to products)
          </label>
        </div>

        <div className="flex justify-end gap-3 mt-6">
          <Button variant="secondary" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" disabled={submitting}>
            {submitting && <Loader2 size={16} className="animate-spin" />}
            {submitting ? "Saving..." : editing ? "Save changes" : "Create supplier"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
