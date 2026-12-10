"use client";

import { useState, type FormEvent } from "react";
import { Loader2 } from "lucide-react";

import Modal from "@/components/ui/Modal";
import { Button, Field, FormError, inputClass } from "@/components/ui/form";
import { ApiError } from "@/lib/api/client";
import type { StockLevel } from "@/lib/api/types";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";

const MAX_QUANTITY = 2_147_483_647;

interface ReorderLevelFormProps {
  stock: StockLevel;
  onSubmit: (reorderLevel: number) => Promise<void>;
  onClose: () => void;
}

export default function ReorderLevelForm({ stock, onSubmit, onClose }: ReorderLevelFormProps) {
  const [value, setValue] = useState(String(stock.reorder_level));
  const [error, setError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const { pending: submitting, acquire, release } = useSubmitLock();

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setFormError(null);
    const raw = value.trim();
    if (!/^\d+$/.test(raw)) return setError("Whole number of 0 or more.");
    if (Number(raw) > MAX_QUANTITY) return setError("Reorder level is too large.");
    setError(null);

    if (!acquire()) return;
    try {
      await onSubmit(Number(raw));
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
      release();
    }
  };

  return (
    <Modal title="Set reorder level" description={`${stock.product_code} · ${stock.product_name}`} onClose={onClose} locked={submitting}>
      <form onSubmit={handleSubmit} noValidate>
        <FormError message={formError} />
        <Field
          id="reorder-level"
          label="Reorder level"
          required
          error={error ?? undefined}
          hint="The product is flagged as low stock when available units fall to this level. 0 turns the flag off."
        >
          <input
            id="reorder-level"
            inputMode="numeric"
            value={value}
            onChange={(e) => {
              setValue(e.target.value);
              setError(null);
            }}
            disabled={submitting}
            aria-invalid={Boolean(error)}
            aria-describedby="reorder-level-msg"
            className={inputClass(Boolean(error))}
          />
        </Field>
        <div className="flex justify-end gap-3 mt-6">
          <Button variant="secondary" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" disabled={submitting}>
            {submitting && <Loader2 size={16} className="animate-spin" />}
            {submitting ? "Saving..." : "Save reorder level"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
