import { api } from "./client";
import type { SalesTarget, SalesTargetInput, UUID } from "./types";

export const salesTargetsApi = {
  list: (signal?: AbortSignal) => api.get<SalesTarget[]>("/sales-targets", signal),
  get: (id: UUID, signal?: AbortSignal) => api.get<SalesTarget>(`/sales-targets/${encodeURIComponent(id)}`, signal),
  create: (input: SalesTargetInput) => api.post<SalesTarget>("/sales-targets", input),
  update: (id: UUID, input: SalesTargetInput) => api.put<SalesTarget>(`/sales-targets/${encodeURIComponent(id)}`, input),
  remove: (id: UUID) => api.delete<SalesTarget>(`/sales-targets/${encodeURIComponent(id)}`),
};