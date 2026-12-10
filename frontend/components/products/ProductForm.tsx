"use client";

import { useState, type FormEvent } from "react";
import { Loader2 } from "lucide-react";

import Modal from "@/components/ui/Modal";
import { Button, Field, FormError, inputClass, MONEY_PATTERN, optional, UUID_PATTERN } from "@/components/ui/form";
import { ApiError } from "@/lib/api/client";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";
import type { Category, Product, ProductInput, Supplier } from "@/lib/api/types";

const MAX_INT = 2_147_483_647;

interface Values {
  product_code: string;
  name: string;
  description: string;
  sku: string;
  category_id: string;
  supplier_id: string;
  unit_price: string;
  cost_price: string;
  quantity_on_hand: string;
  is_active: boolean;
}

type Errors = Partial<Record<keyof Values, string>>;

const money = (value: number | undefined) => (value === undefined ? "" : value.toFixed(2));

function initialValues(product?: Product): Values {
  return {
    product_code: product?.product_code ?? "",
    name: product?.name ?? "",
    description: product?.description ?? "",
    sku: product?.sku ?? "",
    category_id: product?.category_id ?? "",
    supplier_id: product?.supplier_id ?? "",
    unit_price: money(product?.unit_price),
    cost_price: money(product?.cost_price),
    quantity_on_hand: product ? String(product.quantity_on_hand) : "0",
    is_active: product?.is_active ?? true,
  };
}

function validateMoney(value: string, label: string): string | undefined {
  const v = value.trim();
  if (!v) return `${label} is required.`;
  if (!MONEY_PATTERN.test(v)) return "Enter an amount with at most 2 decimal places.";
  if (Number(v) <= 0) return `${label} must be greater than 0.`;
  return undefined;
}

/** Mirrors the backend's ProductCreate schema. */
function validate(v: Values): Errors {
  const errors: Errors = {};
  const code = v.product_code.trim();
  if (!code) errors.product_code = "Product code is required.";
  else if (code.length < 3 || code.length > 30) errors.product_code = "Use 3 to 30 characters.";
  const name = v.name.trim();
  if (!name) errors.name = "Name is required.";
  else if (name.length < 2 || name.length > 200) errors.name = "Use 2 to 200 characters.";
  if (v.sku.trim().length > 100) errors.sku = "At most 100 characters.";
  if (v.category_id.trim() && !UUID_PATTERN.test(v.category_id.trim())) errors.category_id = "Select a category from the list.";
  if (v.supplier_id.trim() && !UUID_PATTERN.test(v.supplier_id.trim())) errors.supplier_id = "Select a supplier from the list.";
  errors.unit_price = validateMoney(v.unit_price, "Unit price");
  errors.cost_price = validateMoney(v.cost_price, "Cost price");
  const qty = v.quantity_on_hand.trim();
  if (!/^\d+$/.test(qty)) errors.quantity_on_hand = "Enter a whole number of 0 or more.";
  else if (Number(qty) > MAX_INT) errors.quantity_on_hand = `At most ${MAX_INT.toLocaleString("en-US")}.`;
  for (const key of Object.keys(errors) as (keyof Values)[]) if (!errors[key]) delete errors[key];
  return errors;
}

function toInput(v: Values): ProductInput {
  return {
    product_code: v.product_code.trim(),
    name: v.name.trim(),
    description: optional(v.description),
    sku: optional(v.sku),
    category_id: optional(v.category_id),
    supplier_id: optional(v.supplier_id),
    unit_price: v.unit_price.trim(),
    cost_price: v.cost_price.trim(),
    quantity_on_hand: Number(v.quantity_on_hand.trim()),
    is_active: v.is_active,
  };
}

/** Map backend conflicts and missing references to the field they concern. */
function fieldForServerError(error: ApiError): keyof Values | null {
  if (error.status === 409 && /product code/i.test(error.message)) return "product_code";
  if (error.status === 409 && /sku/i.test(error.message)) return "sku";
  if (error.status === 404 && /category/i.test(error.message)) return "category_id";
  if (error.status === 404 && /supplier/i.test(error.message)) return "supplier_id";
  return null;
}

interface ProductFormProps {
  product?: Product;
  /** Choices for the category and supplier pickers, loaded from the API. */
  categories: Category[];
  suppliers: Supplier[];
  onSubmit: (input: ProductInput) => Promise<void>;
  onClose: () => void;
}

export default function ProductForm({ product, categories, suppliers, onSubmit, onClose }: ProductFormProps) {
  const [values, setValues] = useState<Values>(() => initialValues(product));
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const { pending: submitting, acquire, release } = useSubmitLock();
  const editing = Boolean(product);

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
        const field = fieldForServerError(error);
        if (field) setErrors({ [field]: error.message });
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

  const text = (key: Exclude<keyof Values, "is_active">, extra: Record<string, string | number> = {}) => ({
    id: `product-${key}`,
    value: values[key],
    onChange: (e: { target: { value: string } }) => set(key, e.target.value),
    "aria-invalid": Boolean(errors[key]),
    "aria-describedby": `product-${key}-msg`,
    disabled: submitting,
    className: inputClass(Boolean(errors[key])),
    ...extra,
  });

  return (
    <Modal
      title={editing ? "Edit product" : "New product"}
      description={editing ? product?.product_code : "Add a product to the catalogue."}
      onClose={onClose}
      locked={submitting}
      size="lg"
    >
      <form onSubmit={handleSubmit} noValidate>
        <FormError message={formError} />
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Field id="product-product_code" label="Product code" required error={errors.product_code} hint="3 to 30 characters, unique">
            <input {...text("product_code", { maxLength: 30 })} />
          </Field>
          <Field id="product-sku" label="SKU" error={errors.sku} hint="Optional, unique">
            <input {...text("sku", { maxLength: 100 })} />
          </Field>
          <Field id="product-name" label="Name" required error={errors.name} className="sm:col-span-2">
            <input {...text("name", { maxLength: 200 })} />
          </Field>
          <Field id="product-description" label="Description" error={errors.description} className="sm:col-span-2">
            <textarea {...text("description", { rows: 3 })} />
          </Field>
          <Field id="product-unit_price" label="Unit price (USD)" required error={errors.unit_price}>
            <input {...text("unit_price", { inputMode: "decimal", placeholder: "0.00" })} />
          </Field>
          <Field id="product-cost_price" label="Cost price (USD)" required error={errors.cost_price}>
            <input {...text("cost_price", { inputMode: "decimal", placeholder: "0.00" })} />
          </Field>
          <Field id="product-quantity_on_hand" label="Quantity on hand" required error={errors.quantity_on_hand}>
            <input {...text("quantity_on_hand", { inputMode: "numeric" })} />
          </Field>
          <div className="flex items-end pb-2">
            <label className="inline-flex items-center gap-2 text-sm text-slate-700">
              <input
                type="checkbox"
                checked={values.is_active}
                onChange={(e) => set("is_active", e.target.checked)}
                disabled={submitting}
                className="h-4 w-4 rounded border-slate-300"
              />
              Active (available for sale)
            </label>
          </div>
          <Field id="product-category_id" label="Category" error={errors.category_id} hint="Optional">
            <select {...text("category_id")}>
              <option value="">No category</option>
              {categories
                .filter((c) => c.is_active || c.id === product?.category_id)
                .map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                    {c.is_active ? "" : " (inactive)"}
                  </option>
                ))}
            </select>
          </Field>
          <Field id="product-supplier_id" label="Supplier" error={errors.supplier_id} hint="Optional">
            <select {...text("supplier_id")}>
              <option value="">No supplier</option>
              {suppliers
                .filter((s) => s.is_active || s.id === product?.supplier_id)
                .map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} ({s.supplier_code}){s.is_active ? "" : " (inactive)"}
                  </option>
                ))}
            </select>
          </Field>
        </div>

        <div className="flex justify-end gap-3 mt-6">
          <Button variant="secondary" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" disabled={submitting}>
            {submitting && <Loader2 size={16} className="animate-spin" />}
            {submitting ? "Saving..." : editing ? "Save changes" : "Create product"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
