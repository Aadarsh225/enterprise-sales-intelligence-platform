"use client";

import { useState, type FormEvent } from "react";
import { Loader2 } from "lucide-react";

import { Button, Field, FormError, inputClass, MONEY_PATTERN, optional } from "@/components/ui/form";
import { ApiError } from "@/lib/api/client";
import type { PaymentInput, PaymentMethod, UUID } from "@/lib/api/types";
import { formatCurrency, PAYMENT_METHOD_LABELS } from "@/lib/format";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";

const METHODS = Object.keys(PAYMENT_METHOD_LABELS) as PaymentMethod[];

interface Values {
  payment_method: PaymentMethod;
  payment_status: "COMPLETED" | "PENDING";
  amount: string;
  payment_reference: string;
}

type Errors = Partial<Record<keyof Values, string>>;

const cents = (value: number) => Math.round(value * 100);

/** Mirrors the backend's PaymentCreate schema and its balance rule. */
function validate(v: Values, available: number): Errors {
  const errors: Errors = {};
  const amount = v.amount.trim();
  if (!amount) errors.amount = "Amount is required.";
  else if (!MONEY_PATTERN.test(amount) || cents(Number(amount)) <= 0) errors.amount = "Enter a positive amount with at most 2 decimals.";
  else if (cents(Number(amount)) > cents(available)) errors.amount = `At most ${formatCurrency(available)} can be recorded.`;
  const reference = v.payment_reference.trim();
  if (reference && (reference.length < 3 || reference.length > 100)) errors.payment_reference = "Use 3 to 100 characters.";
  return errors;
}

interface PaymentFormProps {
  orderId: UUID;
  /** Order total minus completed and pending payments. */
  available: number;
  onSubmit: (input: PaymentInput) => Promise<void>;
  onCancel: () => void;
}

export default function PaymentForm({ orderId, available, onSubmit, onCancel }: PaymentFormProps) {
  const [values, setValues] = useState<Values>({
    payment_method: "CARD",
    payment_status: "COMPLETED",
    amount: available.toFixed(2),
    payment_reference: "",
  });
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const { pending: submitting, acquire, release } = useSubmitLock();

  const set = <K extends keyof Values>(key: K, value: Values[K]) => {
    setValues((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, [key]: undefined }));
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const found = validate(values, available);
    setErrors(found);
    setFormError(null);
    if (Object.keys(found).length > 0) return;

    if (!acquire()) return;
    try {
      await onSubmit({
        order_id: orderId,
        payment_method: values.payment_method,
        payment_status: values.payment_status,
        amount: values.amount.trim(),
        payment_reference: optional(values.payment_reference),
      });
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.status === 409 && /reference/i.test(error.message)) setErrors({ payment_reference: error.message });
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
    <form onSubmit={handleSubmit} noValidate className="rounded-lg border border-blue-100 bg-blue-50/40 p-4" aria-label="Record payment">
      <FormError message={formError} />
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <Field id="payment-amount" label="Amount" required error={errors.amount} hint={`Up to ${formatCurrency(available)}`}>
          <input
            id="payment-amount"
            inputMode="decimal"
            value={values.amount}
            onChange={(e) => set("amount", e.target.value)}
            disabled={submitting}
            aria-invalid={Boolean(errors.amount)}
            aria-describedby="payment-amount-msg"
            className={inputClass(Boolean(errors.amount))}
          />
        </Field>
        <Field id="payment-payment_method" label="Method" required>
          <select
            id="payment-payment_method"
            value={values.payment_method}
            onChange={(e) => set("payment_method", e.target.value as PaymentMethod)}
            disabled={submitting}
            className={inputClass()}
          >
            {METHODS.map((method) => (
              <option key={method} value={method}>
                {PAYMENT_METHOD_LABELS[method]}
              </option>
            ))}
          </select>
        </Field>
        <Field id="payment-payment_status" label="Status" required hint="Pending payments reserve part of the balance.">
          <select
            id="payment-payment_status"
            value={values.payment_status}
            onChange={(e) => set("payment_status", e.target.value as Values["payment_status"])}
            disabled={submitting}
            aria-describedby="payment-payment_status-msg"
            className={inputClass()}
          >
            <option value="COMPLETED">Completed (money received)</option>
            <option value="PENDING">Pending</option>
          </select>
        </Field>
        <Field id="payment-payment_reference" label="Reference" error={errors.payment_reference} hint="Optional; generated when empty">
          <input
            id="payment-payment_reference"
            value={values.payment_reference}
            onChange={(e) => set("payment_reference", e.target.value)}
            maxLength={100}
            disabled={submitting}
            aria-invalid={Boolean(errors.payment_reference)}
            aria-describedby="payment-payment_reference-msg"
            className={inputClass(Boolean(errors.payment_reference))}
          />
        </Field>
      </div>
      <div className="flex justify-end gap-3 mt-4">
        <Button variant="secondary" onClick={onCancel} disabled={submitting}>
          Cancel
        </Button>
        <Button type="submit" disabled={submitting}>
          {submitting && <Loader2 size={16} className="animate-spin" />}
          {submitting ? "Saving..." : "Save payment"}
        </Button>
      </div>
    </form>
  );
}
