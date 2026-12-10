"use client";

import { useState, type FormEvent } from "react";
import { Loader2 } from "lucide-react";

import Modal from "@/components/ui/Modal";
import { Button, Field, FormError, inputClass, optional } from "@/components/ui/form";
import { ApiError } from "@/lib/api/client";
import type { ManualMovementType, StockLevel, StockMovementInput } from "@/lib/api/types";
import { formatNumber } from "@/lib/format";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";

const MAX_QUANTITY = 2_147_483_647;

const TYPES: { value: ManualMovementType; label: string }[] = [
  { value: "PURCHASE", label: "Stock in: purchase / delivery" },
  { value: "RETURN", label: "Stock in: customer return" },
  { value: "DAMAGE", label: "Stock out: damaged or lost" },
  { value: "ADJUSTMENT", label: "Adjustment (+ or −, e.g. after a count)" },
];

interface Values {
  transaction_type: ManualMovementType;
  quantity: string;
  notes: string;
}

type Errors = Partial<Record<keyof Values, string>>;

/** Mirrors the backend's StockMovementCreate schema; the server re-checks stock. */
function validate(v: Values, stock: StockLevel): Errors {
  const errors: Errors = {};
  const raw = v.quantity.trim();
  const adjustment = v.transaction_type === "ADJUSTMENT";
  if (!raw) errors.quantity = "Quantity is required.";
  else if (!(adjustment ? /^[+-]?\d+$/ : /^\d+$/).test(raw)) errors.quantity = adjustment ? "Whole number, e.g. 5 or -3." : "Whole number of at least 1.";
  else {
    const n = Number(raw);
    if (n === 0) errors.quantity = adjustment ? "Cannot be zero." : "Whole number of at least 1.";
    else if (Math.abs(n) > MAX_QUANTITY) errors.quantity = "Quantity is too large.";
    else {
      const out = v.transaction_type === "DAMAGE" ? n : adjustment && n < 0 ? -n : 0;
      if (out > stock.quantity_available) errors.quantity = `Only ${formatNumber(stock.quantity_available)} available.`;
    }
  }
  if (v.notes.trim().length > 500) errors.notes = "At most 500 characters.";
  return errors;
}

interface MovementFormProps {
  stock: StockLevel;
  onSubmit: (input: StockMovementInput) => Promise<void>;
  onClose: () => void;
}

export default function MovementForm({ stock, onSubmit, onClose }: MovementFormProps) {
  const [values, setValues] = useState<Values>({ transaction_type: "PURCHASE", quantity: "", notes: "" });
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const { pending: submitting, acquire, release } = useSubmitLock();

  const set = <K extends keyof Values>(key: K, value: Values[K]) => {
    setValues((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, [key]: undefined }));
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const found = validate(values, stock);
    setErrors(found);
    setFormError(null);
    if (Object.keys(found).length > 0) return;

    if (!acquire()) return;
    try {
      await onSubmit({
        product_id: stock.product_id,
        transaction_type: values.transaction_type,
        quantity: Number(values.quantity.trim()),
        notes: optional(values.notes),
      });
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.status === 409) setErrors({ quantity: error.message });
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

  const adjustment = values.transaction_type === "ADJUSTMENT";

  return (
    <Modal title="Record stock movement" description={`${stock.product_code} · ${stock.product_name}`} onClose={onClose} locked={submitting}>
      <form onSubmit={handleSubmit} noValidate>
        <FormError message={formError} />
        <p className="mb-4 text-sm text-slate-600">
          On hand <span className="font-semibold text-slate-900">{formatNumber(stock.quantity_on_hand)}</span>, available{" "}
          <span className="font-semibold text-slate-900" data-testid="movement-available">
            {formatNumber(stock.quantity_available)}
          </span>
          .
        </p>
        <div className="space-y-4">
          <Field id="movement-type" label="Movement" required>
            <select
              id="movement-type"
              value={values.transaction_type}
              onChange={(e) => set("transaction_type", e.target.value as ManualMovementType)}
              disabled={submitting}
              className={inputClass()}
            >
              {TYPES.map((type) => (
                <option key={type.value} value={type.value}>
                  {type.label}
                </option>
              ))}
            </select>
          </Field>
          <Field
            id="movement-quantity"
            label="Quantity"
            required
            error={errors.quantity}
            hint={adjustment ? "Positive adds stock, negative removes it." : "Number of units."}
          >
            <input
              id="movement-quantity"
              inputMode="numeric"
              value={values.quantity}
              onChange={(e) => set("quantity", e.target.value)}
              disabled={submitting}
              aria-invalid={Boolean(errors.quantity)}
              aria-describedby="movement-quantity-msg"
              className={inputClass(Boolean(errors.quantity))}
            />
          </Field>
          <Field id="movement-notes" label="Notes" error={errors.notes} hint="For example a delivery note or count reference.">
            <textarea
              id="movement-notes"
              rows={2}
              value={values.notes}
              onChange={(e) => set("notes", e.target.value)}
              maxLength={500}
              disabled={submitting}
              aria-invalid={Boolean(errors.notes)}
              aria-describedby="movement-notes-msg"
              className={inputClass(Boolean(errors.notes))}
            />
          </Field>
        </div>
        <div className="flex justify-end gap-3 mt-6">
          <Button variant="secondary" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" disabled={submitting}>
            {submitting && <Loader2 size={16} className="animate-spin" />}
            {submitting ? "Saving..." : "Record movement"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
