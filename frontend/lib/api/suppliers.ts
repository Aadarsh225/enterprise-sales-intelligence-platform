import { api } from "./client";
import type { Supplier, SupplierInput, UUID } from "./types";

export const suppliersApi = {
  list: (signal?: AbortSignal) => api.get<Supplier[]>("/suppliers", signal),
  get: (id: UUID, signal?: AbortSignal) => api.get<Supplier>(`/suppliers/${encodeURIComponent(id)}`, signal),
  create: (input: SupplierInput) => api.post<Supplier>("/suppliers", input),
  update: (id: UUID, input: SupplierInput) => api.put<Supplier>(`/suppliers/${encodeURIComponent(id)}`, input),
  remove: (id: UUID) => api.delete<Supplier>(`/suppliers/${encodeURIComponent(id)}`),
};
