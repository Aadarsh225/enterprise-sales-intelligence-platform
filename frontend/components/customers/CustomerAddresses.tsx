"use client";

import { useCallback, useState, type FormEvent } from "react";
import { Loader2, Pencil, Plus, Star, Trash2 } from "lucide-react";

import { useAuth } from "@/components/auth/AuthProvider";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { useToast } from "@/components/ui/Toast";
import { Button, Field, FormError, inputClass, optional } from "@/components/ui/form";
import { ApiError } from "@/lib/api/client";
import { customersApi } from "@/lib/api/customers";
import type { AddressType, CustomerAddress, CustomerAddressInput, UUID } from "@/lib/api/types";
import { ADDRESS_TYPE_LABELS, formatAddress } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";

type Values = Record<Exclude<keyof CustomerAddressInput, "is_default" | "address_type">, string> & {
  address_type: AddressType;
  is_default: boolean;
};
type Errors = Partial<Record<keyof Values, string>>;

const LIMITS: Partial<Record<keyof Values, number>> = {
  address_line_1: 255,
  address_line_2: 255,
  city: 100,
  state_province: 100,
  postal_code: 20,
  country: 100,
};

function initialValues(address?: CustomerAddress): Values {
  return {
    address_type: address?.address_type ?? "SHIPPING",
    address_line_1: address?.address_line_1 ?? "",
    address_line_2: address?.address_line_2 ?? "",
    city: address?.city ?? "",
    state_province: address?.state_province ?? "",
    postal_code: address?.postal_code ?? "",
    country: address?.country ?? "",
    is_default: address?.is_default ?? false,
  };
}

/** Mirrors the backend's CustomerAddressCreate schema. */
function validate(v: Values): Errors {
  const errors: Errors = {};
  if (!v.address_line_1.trim()) errors.address_line_1 = "Address line 1 is required.";
  if (!v.city.trim()) errors.city = "City is required.";
  if (v.country.trim().length < 2) errors.country = "Country is required (at least 2 characters).";
  for (const [key, max] of Object.entries(LIMITS) as [keyof Values, number][]) {
    if (!errors[key] && String(v[key]).trim().length > max) errors[key] = `At most ${max} characters.`;
  }
  return errors;
}

function toInput(v: Values): CustomerAddressInput {
  return {
    address_type: v.address_type,
    address_line_1: v.address_line_1.trim(),
    address_line_2: optional(v.address_line_2),
    city: v.city.trim(),
    state_province: optional(v.state_province),
    postal_code: optional(v.postal_code),
    country: v.country.trim(),
    is_default: v.is_default,
  };
}

function AddressForm({
  address,
  onSubmit,
  onCancel,
}: {
  address?: CustomerAddress;
  onSubmit: (input: CustomerAddressInput) => Promise<void>;
  onCancel: () => void;
}) {
  const [values, setValues] = useState<Values>(() => initialValues(address));
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const { pending, acquire, release } = useSubmitLock();

  const set = <K extends keyof Values>(key: K, value: Values[K]) => {
    setValues((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, [key]: undefined }));
  };

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const found = validate(values);
    setErrors(found);
    setFormError(null);
    if (Object.keys(found).length > 0 || !acquire()) return;
    try {
      await onSubmit(toInput(values));
    } catch (error) {
      if (error instanceof ApiError) {
        setErrors(error.fieldErrors as Errors);
        setFormError(error.message);
      } else {
        setFormError("The address could not be saved.");
      }
    } finally {
      release();
    }
  };

  const text = (key: Exclude<keyof Values, "address_type" | "is_default">, label: string, required = false) => (
    <Field id={`address-${key}`} label={label} error={errors[key]} required={required}>
      <input
        id={`address-${key}`}
        value={values[key]}
        onChange={(e) => set(key, e.target.value)}
        aria-invalid={Boolean(errors[key])}
        aria-describedby={errors[key] ? `address-${key}-msg` : undefined}
        className={inputClass(Boolean(errors[key]))}
      />
    </Field>
  );

  return (
    <form onSubmit={submit} noValidate aria-label={address ? "Edit address" : "Add address"} className="rounded-lg border border-slate-200 p-4 space-y-3">
      <FormError message={formError} />
      <div className="grid gap-3 sm:grid-cols-2">
        <Field id="address-address_type" label="Type" required>
          <select
            id="address-address_type"
            value={values.address_type}
            onChange={(e) => set("address_type", e.target.value as AddressType)}
            className={inputClass()}
          >
            {(Object.keys(ADDRESS_TYPE_LABELS) as AddressType[]).map((type) => (
              <option key={type} value={type}>
                {ADDRESS_TYPE_LABELS[type]}
              </option>
            ))}
          </select>
        </Field>
        <div className="flex items-end pb-2">
          <label className="inline-flex items-center gap-2 text-sm text-slate-700">
            <input
              id="address-is_default"
              type="checkbox"
              checked={values.is_default}
              onChange={(e) => set("is_default", e.target.checked)}
            />
            Default {ADDRESS_TYPE_LABELS[values.address_type].toLowerCase()} address
          </label>
        </div>
        {text("address_line_1", "Address line 1", true)}
        {text("address_line_2", "Address line 2")}
        {text("city", "City", true)}
        {text("state_province", "State / province")}
        {text("postal_code", "Postal code")}
        {text("country", "Country", true)}
      </div>
      <div className="flex justify-end gap-2">
        <Button type="button" variant="secondary" onClick={onCancel} disabled={pending}>
          Cancel
        </Button>
        <Button type="submit" disabled={pending}>
          {pending && <Loader2 size={16} className="animate-spin" />}
          {address ? "Save address" : "Add address"}
        </Button>
      </div>
    </form>
  );
}

/** A customer's addresses, with add, edit and remove for users who can edit customers. */
export default function CustomerAddresses({ customerId }: { customerId: UUID }) {
  const toast = useToast();
  const { can } = useAuth();
  const canEdit = can("customer:update");
  const loader = useCallback((signal: AbortSignal) => customersApi.addresses(customerId, signal), [customerId]);
  const addresses = useApiData(loader);
  const [editing, setEditing] = useState<"new" | CustomerAddress | null>(null);
  const [removing, setRemoving] = useState<CustomerAddress | null>(null);
  const [removeError, setRemoveError] = useState<string | null>(null);
  const { pending: busy, acquire, release } = useSubmitLock();

  const save = async (input: CustomerAddressInput) => {
    if (editing === "new") {
      await customersApi.addAddress(customerId, input);
      toast.success("Address added.");
    } else if (editing) {
      await customersApi.updateAddress(customerId, editing.id, input);
      toast.success("Address updated.");
    }
    setEditing(null);
    addresses.reload();
  };

  const remove = async (address: CustomerAddress) => {
    if (!acquire()) return;
    setRemoveError(null);
    try {
      await customersApi.removeAddress(customerId, address.id);
      setRemoving(null);
      toast.success("Address removed.");
      addresses.reload();
    } catch (error) {
      setRemoveError(error instanceof ApiError ? error.message : "The address could not be removed.");
    } finally {
      release();
    }
  };

  return (
    <section aria-labelledby="customer-addresses-heading" className="space-y-3">
      <div className="flex items-center justify-between">
        <h3 id="customer-addresses-heading" className="text-sm font-semibold text-slate-900">
          Addresses
        </h3>
        {canEdit && editing === null && (
          <Button variant="secondary" onClick={() => setEditing("new")}>
            <Plus size={16} />
            Add address
          </Button>
        )}
      </div>

      {editing !== null && (
        <AddressForm
          key={editing === "new" ? "new" : editing.id}
          address={editing === "new" ? undefined : editing}
          onSubmit={save}
          onCancel={() => setEditing(null)}
        />
      )}

      {addresses.loading && !addresses.data ? (
        <LoadingState label="Loading addresses..." />
      ) : addresses.error && !addresses.data ? (
        <ErrorState error={addresses.error} onRetry={addresses.reload} />
      ) : addresses.data && addresses.data.length === 0 ? (
        <p className="text-sm text-slate-500">No addresses recorded.</p>
      ) : (
        <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
          {(addresses.data ?? []).map((address) => (
            <li key={address.id} className="p-3" data-testid="address-row">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-xs font-semibold uppercase text-slate-500 flex items-center gap-1">
                    {ADDRESS_TYPE_LABELS[address.address_type]}
                    {address.is_default && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-blue-50 px-2 py-0.5 text-[11px] font-medium normal-case text-blue-700">
                        <Star size={11} />
                        Default
                      </span>
                    )}
                  </p>
                  <p className="mt-1 text-sm text-slate-800">{formatAddress(address)}</p>
                </div>
                {canEdit && (
                  <div className="flex gap-1 shrink-0">
                    <button
                      type="button"
                      onClick={() => setEditing(address)}
                      aria-label={`Edit address ${formatAddress(address)}`}
                      className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 hover:text-blue-600"
                    >
                      <Pencil size={15} />
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setRemoving(address);
                        setRemoveError(null);
                      }}
                      aria-label={`Remove address ${formatAddress(address)}`}
                      className="p-2 rounded-lg text-slate-500 hover:bg-red-50 hover:text-red-600"
                    >
                      <Trash2 size={15} />
                    </button>
                  </div>
                )}
              </div>
              {removing?.id === address.id && (
                <div role="alertdialog" aria-label="Remove address" className="mt-3 rounded-lg bg-red-50 p-3 text-sm text-red-800">
                  <p>Remove this address? Orders already placed keep their own copy of the address.</p>
                  {removeError && <p className="mt-1 font-medium">{removeError}</p>}
                  <div className="mt-2 flex gap-2">
                    <Button variant="danger" onClick={() => remove(address)} disabled={busy}>
                      Remove address
                    </Button>
                    <Button variant="secondary" onClick={() => setRemoving(null)} disabled={busy}>
                      Keep
                    </Button>
                  </div>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
