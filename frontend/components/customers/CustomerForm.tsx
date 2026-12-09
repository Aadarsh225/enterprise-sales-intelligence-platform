"use client";

import { useState, type FormEvent } from "react";
import { Loader2 } from "lucide-react";

import Modal from "@/components/ui/Modal";
import { Button, EMAIL_PATTERN, Field, FormError, inputClass, optional } from "@/components/ui/form";
import { ApiError } from "@/lib/api/client";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";
import type { Customer, CustomerInput, CustomerType } from "@/lib/api/types";

interface Values {
  customer_code: string;
  customer_type: CustomerType;
  company_name: string;
  first_name: string;
  last_name: string;
  email: string;
  phone: string;
}

type Errors = Partial<Record<keyof Values, string>>;

function initialValues(customer?: Customer): Values {
  return {
    customer_code: customer?.customer_code ?? "",
    customer_type: customer?.customer_type ?? "BUSINESS",
    company_name: customer?.company_name ?? "",
    first_name: customer?.first_name ?? "",
    last_name: customer?.last_name ?? "",
    email: customer?.email ?? "",
    phone: customer?.phone ?? "",
  };
}

/** Mirrors the backend's CustomerCreate schema. */
function validate(v: Values): Errors {
  const errors: Errors = {};
  const code = v.customer_code.trim();
  if (!code) errors.customer_code = "Customer code is required.";
  else if (code.length < 3 || code.length > 30) errors.customer_code = "Use 3 to 30 characters.";
  if (v.company_name.trim().length > 200) errors.company_name = "At most 200 characters.";
  if (v.first_name.trim().length > 100) errors.first_name = "At most 100 characters.";
  if (v.last_name.trim().length > 100) errors.last_name = "At most 100 characters.";
  if (v.email.trim() && !EMAIL_PATTERN.test(v.email.trim())) errors.email = "Enter a valid email address.";
  if (v.phone.trim().length > 30) errors.phone = "At most 30 characters.";
  return errors;
}

function toInput(v: Values): CustomerInput {
  return {
    customer_code: v.customer_code.trim(),
    customer_type: v.customer_type,
    company_name: optional(v.company_name),
    first_name: optional(v.first_name),
    last_name: optional(v.last_name),
    email: optional(v.email),
    phone: optional(v.phone),
  };
}

interface CustomerFormProps {
  customer?: Customer;
  onSubmit: (input: CustomerInput) => Promise<void>;
  onClose: () => void;
}

export default function CustomerForm({ customer, onSubmit, onClose }: CustomerFormProps) {
  const [values, setValues] = useState<Values>(() => initialValues(customer));
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const { pending: submitting, acquire, release } = useSubmitLock();
  const editing = Boolean(customer);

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
      await onSubmit(toInput(values));
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.status === 409 && /code/i.test(error.message)) {
          setErrors({ customer_code: error.message });
        } else if (error.status === 422 && Object.keys(error.fieldErrors).length > 0) {
          setErrors(error.fieldErrors as Errors);
          setFormError(error.message);
        } else {
          setFormError(error.message);
        }
      } else {
        setFormError("Something went wrong. Please try again.");
      }
      release();
    }
  };

  const control = (key: keyof Values) => ({
    id: `customer-${key}`,
    "aria-invalid": Boolean(errors[key]),
    "aria-describedby": `customer-${key}-msg`,
    disabled: submitting,
  });

  return (
    <Modal
      title={editing ? "Edit customer" : "New customer"}
      description={editing ? customer?.customer_code : "Add a customer record."}
      onClose={onClose}
      locked={submitting}
      size="lg"
    >
      <form onSubmit={handleSubmit} noValidate>
        <FormError message={formError} />
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Field id="customer-customer_code" label="Customer code" required error={errors.customer_code} hint="3 to 30 characters, unique">
            <input
              {...control("customer_code")}
              value={values.customer_code}
              onChange={(e) => set("customer_code", e.target.value)}
              maxLength={30}
              className={inputClass(Boolean(errors.customer_code))}
            />
          </Field>
          <Field id="customer-customer_type" label="Customer type" required error={errors.customer_type}>
            <select
              {...control("customer_type")}
              value={values.customer_type}
              onChange={(e) => set("customer_type", e.target.value as CustomerType)}
              className={inputClass(Boolean(errors.customer_type))}
            >
              <option value="BUSINESS">Business</option>
              <option value="INDIVIDUAL">Individual</option>
            </select>
          </Field>
          <Field id="customer-company_name" label="Company name" error={errors.company_name} className="sm:col-span-2">
            <input
              {...control("company_name")}
              value={values.company_name}
              onChange={(e) => set("company_name", e.target.value)}
              maxLength={200}
              className={inputClass(Boolean(errors.company_name))}
            />
          </Field>
          <Field id="customer-first_name" label="First name" error={errors.first_name}>
            <input
              {...control("first_name")}
              value={values.first_name}
              onChange={(e) => set("first_name", e.target.value)}
              maxLength={100}
              className={inputClass(Boolean(errors.first_name))}
            />
          </Field>
          <Field id="customer-last_name" label="Last name" error={errors.last_name}>
            <input
              {...control("last_name")}
              value={values.last_name}
              onChange={(e) => set("last_name", e.target.value)}
              maxLength={100}
              className={inputClass(Boolean(errors.last_name))}
            />
          </Field>
          <Field id="customer-email" label="Email" error={errors.email}>
            <input
              {...control("email")}
              type="email"
              value={values.email}
              onChange={(e) => set("email", e.target.value)}
              className={inputClass(Boolean(errors.email))}
            />
          </Field>
          <Field id="customer-phone" label="Phone" error={errors.phone}>
            <input
              {...control("phone")}
              type="tel"
              value={values.phone}
              onChange={(e) => set("phone", e.target.value)}
              maxLength={30}
              className={inputClass(Boolean(errors.phone))}
            />
          </Field>
        </div>

        <div className="flex justify-end gap-3 mt-6">
          <Button variant="secondary" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" disabled={submitting}>
            {submitting && <Loader2 size={16} className="animate-spin" />}
            {submitting ? "Saving..." : editing ? "Save changes" : "Create customer"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
