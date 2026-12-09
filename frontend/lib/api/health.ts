import { api } from "./client";
import type { HealthStatus } from "./types";

export const healthApi = {
  service: (signal?: AbortSignal) => api.get<HealthStatus>("/health", signal),
  database: (signal?: AbortSignal) => api.get<HealthStatus>("/health/database", signal),
};
