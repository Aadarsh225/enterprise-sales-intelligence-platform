"use client";

import { useMemo, useRef, useState, type FormEvent } from "react";
import { Loader2, Plus, Trash2 } from "lucide-react";

import Modal from "@/components/ui/Modal";
import { Button, Field, FormError, inputClass, MONEY_PATTERN, optional } from "@/components/ui/form";
import { ApiError } from "@/lib/api/client";
import { customersApi } from "@/lib/api/customers";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";
import type { AddressType, Customer, CustomerAddress, Employee, Order, OrderInput, Product } from "@/lib/api/types";
import { customerName, formatAddress, formatCurrency } from "@/lib/format";

const MAX_INT = 2_147_483_647;

interface ItemValues {
  key: number;
  product_id: string;
  quantity: string;
  unit_price: string;
}

interface ItemErrors {
  product_id?: string;
  quantity?: string;
  unit_price?: string;
}

interface Errors {
  customer_id?: string;
  items?: string;
  shipping_address?: string;
  billing_address?: string;
  notes?: string;
  salesperson_id?: string;
  lines: Record<number, ItemErrors>;
}

const noErrors = (): Errors => ({ lines: {} });
const hasErrors = (e: Errors) =>
  Boolean(e.customer_id || e.items || e.shipping_address || e.billing_address || e.notes || e.salesperson_id) ||
  Object.values(e.lines).some((line) => Object.values(line).some(Boolean));

interface OrderFormProps {
  order?: Order;
  customers: Customer[];
  products: Product[];
  /** When given, a salesperson can be chosen; otherwise the field is hidden and left unchanged. */
  employees?: Employee[];
  /**
   * Sales staff must use the catalogue price (the API enforces this): the price
   * follows the chosen product and cannot be typed. A price already stored on
   * the order is kept.
   */
  priceLocked?: boolean;
  onSubmit: (input: OrderInput) => Promise<void>;
  onClose: () => void;
}

/** The customer's default address of a type, else their only address of that type. */
function pickAddress(addresses: CustomerAddress[], type: AddressType): string | null {
  const ofType = addresses.filter((a) => a.address_type === type);
  const chosen = ofType.find((a) => a.is_default) ?? (ofType.length === 1 ? ofType[0] : undefined);
  return chosen ? formatAddress(chosen) : null;
}

export default function OrderForm({ order, customers, products, employees, priceLocked = false, onSubmit, onClose }: OrderFormProps) {
  const editing = Boolean(order);
  const productById = useMemo(() => new Map(products.map((p) => [p.id, p])), [products]);
  const customerIds = useMemo(() => new Set(customers.map((c) => c.id)), [customers]);

  const [customerId, setCustomerId] = useState(order?.customer_id ?? "");
  const [items, setItems] = useState<ItemValues[]>(() =>
    order && order.items.length > 0
      ? order.items.map((item, index) => ({
          key: index + 1,
          product_id: item.product_id,
          quantity: String(item.quantity),
          unit_price: item.unit_price.toFixed(2),
        }))
      : [{ key: 1, product_id: "", quantity: "1", unit_price: "" }],
  );
  const [nextKey, setNextKey] = useState(() => (order?.items.length ?? 1) + 1);
  const [shipping, setShipping] = useState(order?.shipping_address ?? "");
  const [billing, setBilling] = useState(order?.billing_address ?? "");
  const [sameAddress, setSameAddress] = useState(order ? order.shipping_address === order.billing_address : true);
  // New orders: fill the addresses from the chosen customer's saved addresses,
  // without overwriting anything the user has typed.
  const filled = useRef({ shipping: "", billing: "" });
  const latestCustomer = useRef("");
  const [addressHint, setAddressHint] = useState<string | null>(null);

  const fillAddresses = async (id: string) => {
    latestCustomer.current = id;
    setAddressHint(null);
    if (editing || !id) return;
    let addresses: CustomerAddress[];
    try {
      addresses = await customersApi.addresses(id);
    } catch {
      return; // Optional convenience: the user can still type the addresses.
    }
    if (latestCustomer.current !== id) return;
    const ship = pickAddress(addresses, "SHIPPING");
    const bill = pickAddress(addresses, "BILLING") ?? ship;
    if (!ship && !bill) return;
    const untouched = (value: string, previous: string) => !value.trim() || value === previous;
    if (ship) {
      setShipping((current) => (untouched(current, filled.current.shipping) ? ship : current));
      filled.current.shipping = ship;
    }
    if (bill) {
      setBilling((current) => (untouched(current, filled.current.billing) ? bill : current));
      filled.current.billing = bill;
      setSameAddress(bill === ship);
    }
    setAddressHint("Filled from the customer's saved addresses. You can change them for this order.");
  };
  const [notes, setNotes] = useState(order?.notes ?? "");
  const [salespersonId, setSalespersonId] = useState(order?.salesperson_id ?? "");
  const [errors, setErrors] = useState<Errors>(noErrors);
  const [formError, setFormError] = useState<string | null>(null);
  const { pending: submitting, acquire, release } = useSubmitLock();

  // Inactive products cannot be added to new lines, but lines already on the order keep theirs.
  const selectableProducts = (current: string) => products.filter((p) => p.is_active || p.id === current);
  const selectableCustomers = customers.filter((c) => c.is_active || c.id === order?.customer_id);
  // Active employees, plus the order's current salesperson even if deactivated.
  const selectableEmployees = (employees ?? []).filter((e) => e.is_active || e.id === order?.salesperson_id);

  const updateItem = (key: number, patch: Partial<ItemValues>) => {
    setItems((all) => all.map((item) => (item.key === key ? { ...item, ...patch } : item)));
    setErrors((e) => ({ ...e, items: undefined, lines: { ...e.lines, [key]: {} } }));
  };

  const chooseProduct = (key: number, productId: string) => {
    const product = productById.get(productId);
    const current = items.find((i) => i.key === key);
    updateItem(key, {
      product_id: productId,
      // Default the agreed price to the catalogue price; managers can still change it.
      unit_price:
        product && (priceLocked || !current?.unit_price) ? product.unit_price.toFixed(2) : (current?.unit_price ?? ""),
    });
  };

  const addItem = () => {
    setItems((all) => [...all, { key: nextKey, product_id: "", quantity: "1", unit_price: "" }]);
    setNextKey((k) => k + 1);
  };

  const removeItem = (key: number) => setItems((all) => all.filter((item) => item.key !== key));

  /** Estimate only: the backend calculates the authoritative totals. */
  const estimate = items.reduce((sum, item) => {
    const qty = Number(item.quantity);
    const price = Number(item.unit_price);
    return Number.isInteger(qty) && qty > 0 && MONEY_PATTERN.test(item.unit_price.trim()) ? sum + Math.round(qty * price * 100) / 100 : sum;
  }, 0);

  const validate = (): Errors => {
    const found = noErrors();
    if (!customerId) found.customer_id = "Select a customer.";
    else if (!customerIds.has(customerId)) found.customer_id = "Select a customer from the list.";
    if (items.length === 0) found.items = "Add at least one item.";
    for (const item of items) {
      const line: ItemErrors = {};
      if (!item.product_id) line.product_id = "Select a product.";
      else if (!productById.has(item.product_id)) line.product_id = "Select a product from the list.";
      const qty = item.quantity.trim();
      if (!/^\d+$/.test(qty) || Number(qty) < 1) line.quantity = "Whole number of at least 1.";
      else if (Number(qty) > MAX_INT) line.quantity = "Quantity is too large.";
      const price = item.unit_price.trim();
      if (!price) line.unit_price = "Required.";
      else if (!MONEY_PATTERN.test(price)) line.unit_price = "At most 2 decimal places.";
      else if (Number(price) <= 0) line.unit_price = "Must be greater than 0.";
      if (Object.keys(line).length) found.lines[item.key] = line;
    }
    if (shipping.trim().length < 5) found.shipping_address = "Enter at least 5 characters.";
    if (!sameAddress && billing.trim().length < 5) found.billing_address = "Enter at least 5 characters.";
    if (employees && salespersonId && !selectableEmployees.some((e) => e.id === salespersonId)) {
      found.salesperson_id = "Select a salesperson from the list.";
    }
    return found;
  };

  /** Map server field errors such as "items.0.quantity" back to the form. */
  const applyServerErrors = (error: ApiError) => {
    const mapped = noErrors();
    for (const [path, message] of Object.entries(error.fieldErrors)) {
      const [field, index, sub] = path.split(".");
      if (field === "items" && index !== undefined && items[Number(index)]) {
        const key = items[Number(index)].key;
        mapped.lines[key] = { ...mapped.lines[key], [sub ?? "product_id"]: message };
      } else if (field === "items") mapped.items = message;
      else if (field === "customer_id" || field === "shipping_address" || field === "billing_address" || field === "notes") {
        mapped[field] = message;
      }
    }
    setErrors(mapped);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const found = validate();
    setErrors(found);
    setFormError(null);
    if (hasErrors(found)) return;

    const input: OrderInput = {
      customer_id: customerId,
      items: items.map((item) => ({
        product_id: item.product_id,
        quantity: Number(item.quantity.trim()),
        unit_price: item.unit_price.trim(),
      })),
      shipping_address: shipping.trim(),
      billing_address: (sameAddress ? shipping : billing).trim(),
      notes: optional(notes),
      // Only sent when the field is shown, so a failed employee load never clears it.
      ...(employees ? { salesperson_id: salespersonId || null } : {}),
    };

    if (!acquire()) return;
    try {
      await onSubmit(input);
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.status === 422 && Object.keys(error.fieldErrors).length > 0) applyServerErrors(error);
        if (error.status === 404 && /customer/i.test(error.message)) setErrors({ ...noErrors(), customer_id: error.message });
        if (/salesperson/i.test(error.message)) setErrors({ ...noErrors(), salesperson_id: error.message });
        setFormError(error.message);
      } else {
        setFormError("Something went wrong. Please try again.");
      }
      release();
    }
  };

  return (
    <Modal
      title={editing ? `Edit order ${order?.order_number}` : "New order"}
      description={editing ? "Items are replaced with the lines below." : "Create an order for a customer."}
      onClose={onClose}
      locked={submitting}
      size="xl"
    >
      <form onSubmit={handleSubmit} noValidate>
        <FormError message={formError} />

        <Field id="order-customer" label="Customer" required error={errors.customer_id}>
          <select
            id="order-customer"
            value={customerId}
            onChange={(e) => {
              setCustomerId(e.target.value);
              setErrors((x) => ({ ...x, customer_id: undefined }));
              void fillAddresses(e.target.value);
            }}
            disabled={submitting}
            aria-invalid={Boolean(errors.customer_id)}
            aria-describedby="order-customer-msg"
            className={inputClass(Boolean(errors.customer_id))}
          >
            <option value="">Select a customer...</option>
            {selectableCustomers.map((c) => (
              <option key={c.id} value={c.id}>
                {customerName(c)} ({c.customer_code})
              </option>
            ))}
          </select>
        </Field>

        {employees && (
          <Field id="order-salesperson" label="Salesperson" error={errors.salesperson_id} hint="Credited with the sale for sales targets." className="mt-4">
            <select
              id="order-salesperson"
              value={salespersonId}
              onChange={(e) => {
                setSalespersonId(e.target.value);
                setErrors((x) => ({ ...x, salesperson_id: undefined }));
              }}
              disabled={submitting}
              aria-invalid={Boolean(errors.salesperson_id)}
              aria-describedby="order-salesperson-msg"
              className={inputClass(Boolean(errors.salesperson_id))}
            >
              <option value="">No salesperson</option>
              {selectableEmployees.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.full_name} ({e.employee_code})
                  {!e.is_active && " (inactive)"}
                </option>
              ))}
            </select>
          </Field>
        )}

        <div className="mt-6">
          <div className="flex items-center justify-between">
            <p className="text-sm font-medium text-slate-700">
              Items <span className="text-red-500">*</span>
            </p>
            <Button variant="secondary" onClick={addItem} disabled={submitting} className="!px-3 !py-1.5">
              <Plus size={15} />
              Add item
            </Button>
          </div>
          {errors.items && <p className="mt-1 text-xs text-red-600">{errors.items}</p>}

          <div className="mt-3 space-y-3">
            {items.map((item, index) => {
              const line = errors.lines[item.key] ?? {};
              const qty = Number(item.quantity);
              const lineEstimate =
                Number.isInteger(qty) && qty > 0 && MONEY_PATTERN.test(item.unit_price.trim()) ? qty * Number(item.unit_price) : null;
              return (
                <div key={item.key} className="grid grid-cols-12 gap-3 items-start rounded-lg border border-slate-200 p-3" data-testid="order-line">
                  <Field id={`item-${item.key}-product`} label={`Product ${index + 1}`} error={line.product_id} className="col-span-12 md:col-span-5">
                    <select
                      id={`item-${item.key}-product`}
                      value={item.product_id}
                      onChange={(e) => chooseProduct(item.key, e.target.value)}
                      disabled={submitting}
                      aria-invalid={Boolean(line.product_id)}
                      aria-describedby={`item-${item.key}-product-msg`}
                      className={inputClass(Boolean(line.product_id))}
                    >
                      <option value="">Select a product...</option>
                      {selectableProducts(item.product_id).map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name} ({p.product_code}) – {formatCurrency(p.unit_price)} · {p.quantity_on_hand} in stock
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field id={`item-${item.key}-quantity`} label="Quantity" error={line.quantity} className="col-span-4 md:col-span-2">
                    <input
                      id={`item-${item.key}-quantity`}
                      inputMode="numeric"
                      value={item.quantity}
                      onChange={(e) => updateItem(item.key, { quantity: e.target.value })}
                      disabled={submitting}
                      aria-invalid={Boolean(line.quantity)}
                      aria-describedby={`item-${item.key}-quantity-msg`}
                      className={inputClass(Boolean(line.quantity))}
                    />
                  </Field>
                  <Field id={`item-${item.key}-price`} label="Unit price" error={line.unit_price} className="col-span-4 md:col-span-2">
                    <input
                      id={`item-${item.key}-price`}
                      inputMode="decimal"
                      value={item.unit_price}
                      onChange={(e) => updateItem(item.key, { unit_price: e.target.value })}
                      disabled={submitting}
                      readOnly={priceLocked}
                      title={priceLocked ? "Catalogue price. Only a manager or administrator can agree a different price." : undefined}
                      aria-invalid={Boolean(line.unit_price)}
                      aria-describedby={`item-${item.key}-price-msg`}
                      className={inputClass(Boolean(line.unit_price))}
                    />
                  </Field>
                  <div className="col-span-3 md:col-span-2">
                    <p className="text-sm font-medium text-slate-700">Line</p>
                    <p className="mt-3 text-sm text-slate-900">{lineEstimate === null ? "—" : formatCurrency(lineEstimate)}</p>
                  </div>
                  <div className="col-span-1 flex justify-end pt-7">
                    <button
                      type="button"
                      onClick={() => removeItem(item.key)}
                      disabled={submitting || items.length === 1}
                      aria-label={`Remove item ${index + 1}`}
                      className="p-2 rounded-lg text-slate-400 hover:bg-red-50 hover:text-red-600 disabled:opacity-30"
                    >
                      <Trash2 size={16} />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="mt-3 flex justify-end text-sm">
            <span className="text-slate-500 mr-2">Estimated total:</span>
            <span className="font-semibold text-slate-900" data-testid="order-estimate">
              {formatCurrency(estimate)}
            </span>
          </div>
          <p className="text-right text-xs text-slate-400">The final total is calculated by the server.</p>
        </div>

        {addressHint && (
          <p className="mt-6 text-xs text-slate-500" data-testid="order-address-hint">
            {addressHint}
          </p>
        )}
        <div className={`${addressHint ? "mt-2" : "mt-6"} grid grid-cols-1 md:grid-cols-2 gap-4`}>
          <Field id="order-shipping" label="Shipping address" required error={errors.shipping_address}>
            <textarea
              id="order-shipping"
              rows={3}
              value={shipping}
              onChange={(e) => {
                setShipping(e.target.value);
                setErrors((x) => ({ ...x, shipping_address: undefined }));
              }}
              disabled={submitting}
              aria-invalid={Boolean(errors.shipping_address)}
              aria-describedby="order-shipping-msg"
              className={inputClass(Boolean(errors.shipping_address))}
            />
          </Field>
          <div>
            <Field id="order-billing" label="Billing address" required error={errors.billing_address}>
              <textarea
                id="order-billing"
                rows={3}
                value={sameAddress ? shipping : billing}
                onChange={(e) => {
                  setBilling(e.target.value);
                  setErrors((x) => ({ ...x, billing_address: undefined }));
                }}
                disabled={submitting || sameAddress}
                aria-invalid={Boolean(errors.billing_address)}
                aria-describedby="order-billing-msg"
                className={inputClass(Boolean(errors.billing_address))}
              />
            </Field>
            <label className="mt-2 inline-flex items-center gap-2 text-sm text-slate-600">
              <input
                id="order-same-address"
                type="checkbox"
                checked={sameAddress}
                onChange={(e) => {
                  setSameAddress(e.target.checked);
                  if (!e.target.checked) setBilling(shipping);
                }}
                disabled={submitting}
                className="h-4 w-4 rounded border-slate-300"
              />
              Same as shipping address
            </label>
          </div>
          <Field id="order-notes" label="Notes" error={errors.notes} className="md:col-span-2">
            <textarea
              id="order-notes"
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              disabled={submitting}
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
            {submitting ? "Saving..." : editing ? "Save changes" : "Create order"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
