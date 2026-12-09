import { api } from "./client";
import type { Customer, CustomerInput, UUID } from "./types";

export const customersApi = {
  list: (signal?: AbortSignal) => api.get<Customer[]>("/customers", signal),
  get: (id: UUID, signal?: AbortSignal) => api.get<Customer>(`/customers/${encodeURIComponent(id)}`, signal),
  create: (input: CustomerInput) => api.post<Customer>("/customers", input),
  update: (id: UUID, input: CustomerInput) => api.put<Customer>(`/customers/${encodeURIComponent(id)}`, input),
  remove: (id: UUID) => api.delete<Customer>(`/customers/${encodeURIComponent(id)}`),
};
