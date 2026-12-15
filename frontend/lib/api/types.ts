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
  /** Employee credited with the sale (added Day 16). */
  salesperson_id: UUID | null;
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
  /** Omit to keep the current salesperson on update; null clears it. */
  salesperson_id?: UUID | null;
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

export interface Department {
  id: UUID;
  name: string;
  description: string | null;
  is_active: boolean;
  employee_count: number;
}

export interface DepartmentInput {
  name: string;
  description: string | null;
  is_active: boolean;
}

export interface Employee {
  id: UUID;
  employee_code: string;
  department_id: UUID;
  department_name: string;
  first_name: string;
  last_name: string;
  full_name: string;
  email: string;
  phone: string | null;
  job_title: string | null;
  /** ISO date, YYYY-MM-DD. */
  hire_date: string;
  is_active: boolean;
}

export interface EmployeeInput {
  employee_code: string;
  department_id: UUID;
  first_name: string;
  last_name: string;
  email: string;
  phone: string | null;
  job_title: string | null;
  hire_date: string;
  is_active: boolean;
}

export interface SalesTarget {
  id: UUID;
  employee_id: UUID | null;
  employee_name: string | null;
  department_id: UUID | null;
  department_name: string | null;
  /** First day of the target month, YYYY-MM-DD. */
  target_period: string;
  target_amount: number;
  /** Non-cancelled orders in the month credited to the owner. */
  achieved_amount: number;
  order_count: number;
  progress_percent: number;
}

export interface SalesTargetInput {
  employee_id: UUID | null;
  department_id: UUID | null;
  target_period: string;
  target_amount: string;
}
export type AuditAction =
  | "CREATE"
  | "UPDATE"
  | "DELETE"
  | "LOGIN"
  | "LOGIN_FAILED"
  | "LOGOUT"
  | "ROLE_ASSIGNED"
  | "ROLE_REVOKED"
  | "REFRESH_TOKEN_REUSED";

/** Column values recorded for a change; money is stored as a string. */
export type AuditValues = Record<string, unknown>;

export interface AuditLogEntry {
  id: UUID;
  created_at: string;
  user_id: UUID | null;
  user_email: string | null;
  user_name: string | null;
  action: AuditAction;
  /** Table name, e.g. "orders". */
  resource_type: string;
  resource_id: UUID | null;
  old_values: AuditValues | null;
  new_values: AuditValues | null;
  ip_address: string | null;
  user_agent: string | null;
}

export interface AuditLogPage {
  items: AuditLogEntry[];
  total: number;
  limit: number;
  offset: number;
}

export interface AuditLogQuery {
  resource_type?: string;
  action?: AuditAction;
  limit?: number;
  offset?: number;
}

/** A sign-in account, as administrators see it (Day 29). */
export interface UserAccount {
  id: UUID;
  first_name: string;
  last_name: string;
  email: string;
  is_active: boolean;
  /** Active role names, sorted. */
  roles: string[];
  created_at: string;
}

export interface RoleInfo {
  name: string;
  description: string | null;
}

export interface UserQuery {
  search?: string;
  /** A role name, or NONE for accounts without a role. */
  role?: string;
  is_active?: boolean;
  limit?: number;
  offset?: number;
}

export interface RolesChange extends UserAccount {
  assigned: string[];
  revoked: string[];
}

/** One page of a list endpoint called with `limit` (added Day 18). */
export interface Page<T> {
  items: T[];
  /** Every match across all pages. */
  total: number;
  limit: number;
  offset: number;
}

export interface CustomerQuery {
  search?: string;
  customer_type?: CustomerType;
  is_active?: boolean;
  sort?: "oldest" | "newest";
  limit?: number;
  offset?: number;
}

export type AddressType = "HOME" | "OFFICE" | "BILLING" | "SHIPPING" | "OTHER";

export interface CustomerAddress {
  id: UUID;
  customer_id: UUID;
  address_type: AddressType;
  address_line_1: string;
  address_line_2: string | null;
  city: string;
  state_province: string | null;
  postal_code: string | null;
  country: string;
  /** The customer's default address of this type. */
  is_default: boolean;
}

export interface CustomerAddressInput {
  address_type: AddressType;
  address_line_1: string;
  address_line_2: string | null;
  city: string;
  state_province: string | null;
  postal_code: string | null;
  country: string;
  is_default: boolean;
}

export interface PurchaseHistoryOrder {
  id: UUID;
  order_number: string;
  order_date: string | null;
  status: OrderStatus;
  item_count: number;
  total_amount: number;
  amount_paid: number;
  balance_due: number;
  payment_status: OrderPaymentStatus;
}

/** Computed from the customer's real orders; cancelled orders are listed but not totalled. */
export interface PurchaseHistory {
  customer_id: UUID;
  summary: {
    order_count: number;
    cancelled_count: number;
    total_spent: number;
    average_order_value: number;
    amount_paid: number;
    balance_due: number;
    first_order_date: string | null;
    last_order_date: string | null;
  };
  top_products: { product_id: UUID; product_code: string | null; name: string | null; quantity: number; amount: number }[];
  orders: PurchaseHistoryOrder[];
}

export type ImportResource = "customers" | "products";
export type ImportStatus = "VALIDATED" | "IMPORTED" | "REJECTED";

export interface ImportRowError {
  /** Line number in the file; the header is line 1. */
  row: number;
  field: string | null;
  message: string;
}

export interface ImportBatch {
  id: UUID;
  resource_type: ImportResource;
  file_name: string;
  status: ImportStatus;
  dry_run: boolean;
  total_rows: number;
  valid_rows: number;
  imported_rows: number;
  rejected_rows: number;
  created_by: UUID | null;
  created_by_email: string | null;
  created_at: string | null;
}

export interface ImportResult extends ImportBatch {
  errors: ImportRowError[];
}

export interface ImportListItem extends ImportBatch {
  error_count: number;
}

export interface ImportTemplate {
  resource_type: ImportResource;
  required: string[];
  optional: string[];
  header: string;
  max_rows: number;
}

export type ImportFileType = "csv" | "xlsx";

export interface ImportInput {
  file_name: string;
  /** The CSV text, or the .xlsx workbook base64-encoded. */
  content: string;
  file_type?: ImportFileType;
  dry_run: boolean;
  skip_invalid: boolean;
}

export type QualitySeverity = "error" | "warning";

export interface QualityCheck {
  id: string;
  entity: string;
  severity: QualitySeverity;
  title: string;
  description: string;
  examined: number;
  failing: number;
  passed: boolean;
  sample: { id: UUID; label: string }[];
}

export interface QualityReport {
  summary: { checks: number; passed: number; failed: number; errors: number; warnings: number };
  checks: QualityCheck[];
}

// --------------------------------------------------------------------------- //
// Sales analytics and RFM segmentation (Day 20). Periods are whole UTC days.
// --------------------------------------------------------------------------- //

export type TrendGranularity = "day" | "week" | "month";

export interface AnalyticsPeriod {
  date_from: string;
  date_to: string;
  days: number;
}

export interface AnalyticsQuery {
  date_from?: string;
  date_to?: string;
}

export interface SalesTotals {
  orders: number;
  order_value: number;
  average_order_value: number;
  customers: number;
  units: number;
  cancelled_orders: number;
  payments_received: number;
}

export interface SalesSummary {
  period: AnalyticsPeriod;
  previous_period: AnalyticsPeriod;
  current: SalesTotals;
  previous: SalesTotals;
  /** null when the previous value was zero. */
  change_percent: Record<keyof SalesTotals, number | null>;
}

export interface TrendPoint {
  period_start: string;
  orders: number;
  order_value: number;
}

export interface SalesTrend {
  period: AnalyticsPeriod;
  granularity: TrendGranularity;
  points: TrendPoint[];
}

export interface StatusBreakdown {
  period: AnalyticsPeriod;
  total_orders: number;
  statuses: { status: OrderStatus; orders: number; share_percent: number; order_value: number }[];
}

export interface TopProduct {
  product_id: UUID;
  product_code: string;
  name: string;
  units: number;
  order_value: number;
  orders: number;
}

export interface TopCustomer {
  customer_id: UUID;
  customer_code: string;
  name: string;
  orders: number;
  order_value: number;
  last_order_date: string | null;
}

export interface CategorySales {
  category_id: UUID | null;
  name: string;
  units: number;
  order_value: number;
  share_percent: number;
}

export interface SalespersonSales {
  employee_id: UUID | null;
  employee_code: string | null;
  name: string;
  orders: number;
  order_value: number;
  share_percent: number;
}

/** Sales by the customer's region (Day 31). */
export type RegionLevel = "country" | "state" | "city";

export interface RegionSales {
  country: string;
  state?: string | null;
  city?: string | null;
  orders: number;
  customers: number;
  order_value: number;
  share_percent: number;
}

export interface RegionReport {
  period: SalesSummary["period"];
  level: RegionLevel;
  regions: RegionSales[];
}

/** Monthly customer cohorts (Day 31). Months are YYYY-MM in UTC. */
export interface CohortMonth {
  offset: number;
  month: string;
  customers: number;
  /** Null when the cohort has no customers. */
  retention_percent: number | null;
  order_value: number;
}

export interface Cohort {
  cohort: string;
  customers: number;
  months: CohortMonth[];
}

export interface CohortReport {
  month_from: string;
  month_to: string;
  new_customers: number;
  cohorts: Cohort[];
  average: { offset: number; retention_percent: number; cohorts_customers: number }[];
}

/** Inventory turnover per product from the stock ledger (Day 31). */
export interface ProductTurnover {
  product_id: UUID;
  product_code: string;
  name: string;
  is_active: boolean;
  opening_stock: number;
  closing_stock: number;
  average_stock: number;
  units_sold: number;
  /** Null when there was no stock to turn over. */
  turnover: number | null;
  /** Null when nothing was sold. */
  days_of_inventory: number | null;
  cost_of_units_sold: number;
}

export interface TurnoverReport {
  period: SalesSummary["period"];
  summary: {
    products: number;
    units_sold: number;
    cost_of_units_sold: number;
    average_stock_value: number;
    turnover: number | null;
    days_of_inventory: number | null;
    not_selling: number;
  };
  products: ProductTurnover[];
}

export type RfmSegment =
  | "Champions"
  | "Loyal customers"
  | "Potential loyalists"
  | "New customers"
  | "Promising"
  | "Need attention"
  | "About to sleep"
  | "At risk"
  | "Can't lose"
  | "Hibernating";

export interface RfmCustomer {
  customer_id: UUID;
  customer_code: string;
  name: string;
  last_order_date: string;
  recency_days: number;
  frequency: number;
  monetary: number;
  r_score: number;
  f_score: number;
  m_score: number;
  rfm_score: string;
  segment: RfmSegment;
}

export interface RfmCustomerPage {
  items: RfmCustomer[];
  total: number;
  limit: number;
  offset: number;
}

export interface RfmSegmentSummary {
  segment: RfmSegment;
  description: string;
  customers: number;
  share_percent: number;
  monetary: number;
  monetary_share_percent: number;
  average_recency_days: number | null;
  average_frequency: number | null;
}

export interface RfmSegments {
  as_of: string;
  customers: number;
  segments: RfmSegmentSummary[];
}

export interface RfmQuery {
  as_of?: string;
  segment?: RfmSegment;
  limit: number;
  offset: number;
}

/** K-means clusters of customers on recency, frequency and spend (Day 32). */
export interface CustomerCluster {
  cluster: number;
  profile: string;
  customers: number;
  share_percent: number;
  monetary: number;
  monetary_share_percent: number;
  average_recency_days: number;
  average_frequency: number;
  average_monetary: number;
}

export interface ClusterReport {
  as_of: string;
  customers: number;
  /** null when there are too few distinct customers to cluster; see note. */
  k: number | null;
  k_selection: "auto" | "fixed";
  silhouette: number | null;
  candidates: { k: number; silhouette: number }[];
  clusters: CustomerCluster[];
  features: string[];
  note?: string;
}

export type ClusteredCustomer = RfmCustomer & { cluster: number };

export interface ClusteredCustomerPage {
  items: ClusteredCustomer[];
  total: number;
  limit: number;
  offset: number;
}

export interface ClusterQuery {
  as_of?: string;
  k?: number;
}

// --------------------------------------------------------------------------- //
// Predictive insights (Day 21). Each model reports `available: false` with a
// reason when the recorded history is too short.
// --------------------------------------------------------------------------- //

export type ForecastMetric = "order_value" | "orders";

export interface ForecastPoint {
  period_start: string;
  value: number;
  lower: number;
  upper: number;
}

export interface SalesForecast {
  available: boolean;
  reason: string | null;
  granularity: TrendGranularity;
  metric: ForecastMetric;
  horizon: number;
  method: string;
  interval_percent: number;
  history: { period_start: string; value: number }[];
  forecast: ForecastPoint[];
  model: { alpha: number; beta: number; phi: number; residual_sd: number } | null;
  backtest: { periods: number; mae: number; naive_mae: number; mape_percent: number | null; beats_naive: boolean } | null;
}

export type ChurnRiskLevel = "low" | "medium" | "high";

export interface ChurnCustomer {
  customer_id: UUID;
  customer_code: string;
  name: string;
  orders: number;
  order_days: number;
  monetary: number;
  last_order_day: string;
  days_since_last_order: number;
  expected_gap_days: number;
  expected_next_order: string;
  days_overdue: number;
  churn_risk: number;
  risk_level: ChurnRiskLevel;
}

export interface ChurnCustomerPage {
  items: ChurnCustomer[];
  total: number;
  limit: number;
  offset: number;
}

export interface ChurnSummary {
  as_of: string;
  method: string;
  prior_weight: number;
  available: boolean;
  reason: string | null;
  typical_gap_days: number | null;
  customers: number;
  levels: { risk_level: ChurnRiskLevel; customers: number; share_percent: number; monetary: number }[];
}

export interface UnusualDay {
  day: string;
  orders: number;
  order_value: number;
  expected_value: number;
  score: number;
  direction: "high" | "low";
}

export interface UnusualDays {
  period: AnalyticsPeriod;
  method: string;
  threshold: number;
  window_days: number;
  available: boolean;
  reason: string | null;
  scored_days: number;
  days: UnusualDay[];
}

export interface UnusualOrder {
  order_id: UUID;
  order_number: string;
  order_date: string;
  customer_code: string;
  customer_name: string;
  total_amount: number;
  score: number;
  direction: "high" | "low";
}

export interface UnusualOrders {
  period: AnalyticsPeriod;
  method: string;
  threshold: number;
  baseline_days: number;
  available: boolean;
  reason: string | null;
  typical_order_value: number | null;
  scored_orders: number;
  orders: UnusualOrder[];
}

// Monitoring (Day 25). Numbers describe the API worker that answered, since it started.
export interface RouteMetrics {
  method: string;
  route: string;
  count: number;
  client_errors: number;
  server_errors: number;
  avg_ms: number;
  max_ms: number;
}

export interface MonitoringMetrics {
  service: { name: string; version: string; environment: string; python: string };
  database: {
    status: "connected" | "unavailable";
    pool: { class: string; size?: number; checkedin?: number; checkedout?: number; overflow?: number };
  };
  requests: {
    pid: number;
    started_at: string;
    uptime_seconds: number;
    requests_total: number;
    client_errors_total: number;
    server_errors_total: number;
    status_counts: Record<string, number>;
    routes: RouteMetrics[];
  };
}
