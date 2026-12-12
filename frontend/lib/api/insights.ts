import { api } from "./client";
import { queryString } from "./query";
import type {
  AnalyticsQuery,
  ChurnCustomerPage,
  ChurnRiskLevel,
  ChurnSummary,
  ForecastMetric,
  SalesForecast,
  TrendGranularity,
  UnusualDays,
  UnusualOrders,
} from "./types";

/** Forecasts, churn risk and anomalies computed by the backend from recorded orders. */
export const insightsApi = {
  forecast: (query: { granularity: TrendGranularity; metric: ForecastMetric; horizon?: number }, signal?: AbortSignal) =>
    api.get<SalesForecast>(`/insights/forecast${queryString(query)}`, signal),
  churnSummary: (query: { as_of?: string }, signal?: AbortSignal) => api.get<ChurnSummary>(`/insights/churn/summary${queryString(query)}`, signal),
  /** One page of customers, highest risk first. */
  churn: (query: { as_of?: string; risk_level?: ChurnRiskLevel; limit: number; offset: number }, signal?: AbortSignal) =>
    api.get<ChurnCustomerPage>(`/insights/churn${queryString(query)}`, signal),
  unusualDays: (query: AnalyticsQuery, signal?: AbortSignal) => api.get<UnusualDays>(`/insights/anomalies/days${queryString(query)}`, signal),
  unusualOrders: (query: AnalyticsQuery, signal?: AbortSignal) => api.get<UnusualOrders>(`/insights/anomalies/orders${queryString(query)}`, signal),
};
