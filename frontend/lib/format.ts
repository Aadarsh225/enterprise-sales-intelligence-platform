import type { AddressType, Customer, CustomerAddress, OrderPaymentStatus, OrderStatus, PaymentMethod, PaymentStatus, StockMovementType } from "@/lib/api/types";

const currency = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const dateFormat = new Intl.DateTimeFormat("en-US", { month: "short", day: "2-digit", year: "numeric" });

export function formatCurrency(value: number): string {
  return currency.format(value);
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? "—" : dateFormat.format(date);
}

export function formatNumber(value: number): string {
  return value.toLocaleString("en-US");
}

/** Company name for businesses, the person's name for individuals, else the code. */
export function customerName(customer: Pick<Customer, "company_name" | "first_name" | "last_name" | "customer_code">): string {
  const person = [customer.first_name, customer.last_name].filter(Boolean).join(" ");
  return customer.company_name || person || customer.customer_code;
}

export const ORDER_STATUS_LABELS: Record<OrderStatus, string> = {
  PENDING: "Pending",
  CONFIRMED: "Confirmed",
  PROCESSING: "Processing",
  SHIPPED: "Shipped",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
};

export const ORDER_STATUS_STYLES: Record<OrderStatus, string> = {
  PENDING: "bg-amber-100 text-amber-700",
  CONFIRMED: "bg-indigo-100 text-indigo-700",
  PROCESSING: "bg-blue-100 text-blue-700",
  SHIPPED: "bg-cyan-100 text-cyan-700",
  DELIVERED: "bg-green-100 text-green-700",
  CANCELLED: "bg-slate-200 text-slate-600",
};

export const ORDER_PAYMENT_STATUS_LABELS: Record<OrderPaymentStatus, string> = {
  UNPAID: "Unpaid",
  PARTIALLY_PAID: "Partially paid",
  PAID: "Paid",
};

export const ORDER_PAYMENT_STATUS_STYLES: Record<OrderPaymentStatus, string> = {
  UNPAID: "bg-red-100 text-red-700",
  PARTIALLY_PAID: "bg-amber-100 text-amber-700",
  PAID: "bg-green-100 text-green-700",
};

export const PAYMENT_METHOD_LABELS: Record<PaymentMethod, string> = {
  CASH: "Cash",
  CARD: "Card",
  BANK_TRANSFER: "Bank transfer",
  ONLINE: "Online",
  OTHER: "Other",
};

export const PAYMENT_STATUS_LABELS: Record<PaymentStatus, string> = {
  PENDING: "Pending",
  COMPLETED: "Completed",
  FAILED: "Failed",
  REFUNDED: "Refunded",
  CANCELLED: "Cancelled",
};

export const PAYMENT_STATUS_STYLES: Record<PaymentStatus, string> = {
  PENDING: "bg-amber-100 text-amber-700",
  COMPLETED: "bg-green-100 text-green-700",
  FAILED: "bg-red-100 text-red-700",
  REFUNDED: "bg-purple-100 text-purple-700",
  CANCELLED: "bg-slate-200 text-slate-600",
};

export const MOVEMENT_TYPE_LABELS: Record<StockMovementType, string> = {
  PURCHASE: "Purchase",
  SALE: "Sale",
  RETURN: "Return",
  ADJUSTMENT: "Adjustment",
  DAMAGE: "Damage",
  TRANSFER: "Transfer",
};

/** Signed quantity for the ledger, e.g. "+5" or "−3". */
export function formatSignedQuantity(value: number): string {
  return value > 0 ? `+${formatNumber(value)}` : `−${formatNumber(Math.abs(value))}`;
}

const dateTimeFormat = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? "—" : dateTimeFormat.format(date);
}
export const ADDRESS_TYPE_LABELS: Record<AddressType, string> = {
  HOME: "Home",
  OFFICE: "Office",
  BILLING: "Billing",
  SHIPPING: "Shipping",
  OTHER: "Other",
};

/** A customer address on one line, e.g. for an order's shipping address. */
export function formatAddress(address: Pick<CustomerAddress, "address_line_1" | "address_line_2" | "city" | "state_province" | "postal_code" | "country">): string {
  const region = [address.state_province, address.postal_code].filter(Boolean).join(" ");
  return [address.address_line_1, address.address_line_2, address.city, region, address.country].filter(Boolean).join(", ");
}
