/**
 * Types mirroring the FastAPI response and request schemas.
 * All identifiers are UUID strings.
 */

export type UUID = string;

export interface HealthStatus {
  status: string;
  service?: string;
  database?: string;
}

export type CustomerType = "INDIVIDUAL" | "BUSINESS";

export interface Customer {
  id: UUID;
  customer_code: string;
  customer_type: CustomerType;
  company_name: string | null;
  first_name: string | null;
  last_name: string | null;
  email: string | null;
  phone: string | null;
  is_active: boolean;
}

export interface CustomerInput {
  customer_code: string;
  customer_type: CustomerType;
  company_name: string | null;
  first_name: string | null;
  last_name: string | null;
  email: string | null;
  phone: string | null;
}

export interface Product {
  id: UUID;
  product_code: string;
  name: string;
  description: string | null;
  category_id: UUID | null;
  supplier_id: UUID | null;
  sku: string | null;
  unit_price: number;
  cost_price: number;
  quantity_on_hand: number;
  is_active: boolean;
}

export interface ProductInput {
  product_code: string;
  name: string;
  description: string | null;
  category_id: UUID | null;
  supplier_id: UUID | null;
  sku: string | null;
  unit_price: string;
  cost_price: string;
  quantity_on_hand: number;
  is_active: boolean;
}

export interface Category {
  id: UUID;
  name: string;
  description: string | null;
  is_active: boolean;
  /** Number of products assigned to this category. */
  product_count: number;
}

export interface CategoryInput {
  name: string;
  description: string | null;
  is_active: boolean;
}

export interface Supplier {
  id: UUID;
  supplier_code: string;
  name: string;
  email: string | null;
  phone: string | null;
  address: string | null;
  city: string | null;
  country: string | null;
  is_active: boolean;
  /** Number of products assigned to this supplier. */
  product_count: number;
}

export interface SupplierInput {
  supplier_code: string;
  name: string;
  email: string | null;
  phone: string | null;
  address: string | null;
  city: string | null;
  country: string | null;
  is_active: boolean;
}

export type OrderStatus = "PENDING" | "CONFIRMED" | "PROCESSING" | "SHIPPED" | "DELIVERED" | "CANCELLED";

export interface OrderItem {
  id: UUID;
  product_id: UUID;
  quantity: number;
  unit_price: number;
  subtotal: number;
}

export interface Order {
  id: UUID;
  customer_id: UUID;
  order_number: string;
  status: OrderStatus;
  items: OrderItem[];
  total_amount: number;
  shipping_address: string;
  billing_address: string;
  notes: string | null;
  /** ISO 8601 timestamp with time zone. */
  order_date: string | null;
  /** Sum of COMPLETED payments. */
  amount_paid: number;
  /** Sum of PENDING payments. */
  amount_pending: number;
  /** total_amount minus amount_paid, never below zero. */
  balance_due: number;
  payment_status: OrderPaymentStatus;
}

export type OrderPaymentStatus = "UNPAID" | "PARTIALLY_PAID" | "PAID";

export interface OrderItemInput {
  product_id: UUID;
  quantity: number;
  unit_price: string;
}

export interface OrderInput {
  customer_id: UUID;
  items: OrderItemInput[];
  shipping_address: string;
  billing_address: string;
  notes: string | null;
}

export type PaymentMethod = "CASH" | "CARD" | "BANK_TRANSFER" | "ONLINE" | "OTHER";
export type PaymentStatus = "PENDING" | "COMPLETED" | "FAILED" | "REFUNDED" | "CANCELLED";

export interface Payment {
  id: UUID;
  order_id: UUID;
  order_number: string;
  payment_reference: string;
  payment_method: PaymentMethod;
  payment_status: PaymentStatus;
  amount: number;
  /** ISO 8601 timestamp with time zone. */
  transaction_date: string;
}

export interface PaymentUpdateInput {
  payment_method: PaymentMethod;
  payment_status: PaymentStatus;
  amount: string;
  payment_reference?: string | null;
  transaction_date?: string | null;
}

export interface PaymentInput extends PaymentUpdateInput {
  order_id: UUID;
}

export interface StockLevel {
  product_id: UUID;
  product_code: string;
  product_name: string;
  is_active: boolean;
  quantity_on_hand: number;
  quantity_reserved: number;
  quantity_available: number;
  /** 0 means low stock is not tracked for the product. */
  reorder_level: number;
  low_stock: boolean;
  updated_at: string | null;
}

export type StockMovementType = "PURCHASE" | "SALE" | "RETURN" | "ADJUSTMENT" | "DAMAGE" | "TRANSFER";
/** Types a user can record; SALE entries come from orders. */
export type ManualMovementType = "PURCHASE" | "RETURN" | "ADJUSTMENT" | "DAMAGE";

export interface StockMovement {
  id: UUID;
  product_id: UUID;
  product_code: string;
  transaction_type: StockMovementType;
  /** Signed: positive for stock in, negative for stock out. */
  quantity: number;
  reference_type: string | null;
  reference_id: UUID | null;
  notes: string | null;
  created_by: UUID | null;
  created_by_name: string | null;
  created_at: string | null;
}

export interface StockMovementInput {
  product_id: UUID;
  transaction_type: ManualMovementType;
  /** Positive for PURCHASE, RETURN and DAMAGE; signed and non-zero for ADJUSTMENT. */
  quantity: number;
  notes: string | null;
}

export interface StockMovementResult {
  movement: StockMovement;
  stock: StockLevel;
}