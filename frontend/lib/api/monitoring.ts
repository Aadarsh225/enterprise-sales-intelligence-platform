import { api } from "./client";
import type { MonitoringMetrics } from "./types";

export const monitoringApi = {
  /** Administrators only. */
  metrics: (signal?: AbortSignal) => api.get<MonitoringMetrics>("/monitoring/metrics", signal),
};
