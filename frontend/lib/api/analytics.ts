import { api } from "./client";
import { queryString } from "./query";
import type {
  AnalyticsQuery,
  CategorySales,
  ClusterQuery,
  ClusterReport,
  ClusteredCustomerPage,
  CohortReport,
  RegionLevel,
  RegionReport,
  RfmCustomerPage,
  RfmQuery,
  RfmSegments,
  SalesSummary,
  SalesTrend,
  SalespersonSales,
  StatusBreakdown,
  TopCustomer,
  TopProduct,
  TrendGranularity,
  TurnoverReport,
} from "./types";

type Ranked<K extends string, T> = { period: SalesSummary["period"] } & Record<K, T[]>;

/** Sales analytics computed by the backend from recorded orders and payments. */
export const analyticsApi = {
  summary: (query: AnalyticsQuery, signal?: AbortSignal) => api.get<SalesSummary>(`/analytics/summary${queryString(query)}`, signal),
  trend: (query: AnalyticsQuery & { granularity: TrendGranularity }, signal?: AbortSignal) =>
    api.get<SalesTrend>(`/analytics/trend${queryString(query)}`, signal),
  status: (query: AnalyticsQuery, signal?: AbortSignal) => api.get<StatusBreakdown>(`/analytics/status${queryString(query)}`, signal),
  topProducts: (query: AnalyticsQuery & { limit?: number }, signal?: AbortSignal) =>
    api.get<Ranked<"products", TopProduct>>(`/analytics/top-products${queryString(query)}`, signal),
  topCustomers: (query: AnalyticsQuery & { limit?: number }, signal?: AbortSignal) =>
    api.get<Ranked<"customers", TopCustomer>>(`/analytics/top-customers${queryString(query)}`, signal),
  categories: (query: AnalyticsQuery, signal?: AbortSignal) =>
    api.get<Ranked<"categories", CategorySales>>(`/analytics/categories${queryString(query)}`, signal),
  salespeople: (query: AnalyticsQuery, signal?: AbortSignal) =>
    api.get<Ranked<"salespeople", SalespersonSales>>(`/analytics/salespeople${queryString(query)}`, signal),
  /** One page of scored customers, highest spend first. */
  rfm: (query: RfmQuery, signal?: AbortSignal) => api.get<RfmCustomerPage>(`/analytics/rfm${queryString(query)}`, signal),
  segments: (query: { as_of?: string }, signal?: AbortSignal) => api.get<RfmSegments>(`/analytics/rfm/segments${queryString(query)}`, signal),
  clusters: (query: ClusterQuery, signal?: AbortSignal) => api.get<ClusterReport>(`/analytics/clusters${queryString(query)}`, signal),
  /** One page of clustered customers, highest spend first; the same as_of and k give the same clusters. */
  clusterCustomers: (query: ClusterQuery & { cluster?: number; limit: number; offset: number }, signal?: AbortSignal) =>
    api.get<ClusteredCustomerPage>(`/analytics/clusters/customers${queryString(query)}`, signal),
  regions: (query: AnalyticsQuery & { level?: RegionLevel }, signal?: AbortSignal) =>
    api.get<RegionReport>(`/analytics/regions${queryString(query)}`, signal),
  cohorts: (query: { months?: number; month_to?: string }, signal?: AbortSignal) =>
    api.get<CohortReport>(`/analytics/cohorts${queryString(query)}`, signal),
  inventoryTurnover: (query: AnalyticsQuery & { sort?: "fastest" | "slowest" }, signal?: AbortSignal) =>
    api.get<TurnoverReport>(`/analytics/inventory-turnover${queryString(query)}`, signal),
};
