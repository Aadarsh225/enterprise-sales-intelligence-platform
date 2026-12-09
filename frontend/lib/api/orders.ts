import { api } from "./client";
import type { Order, OrderInput, UUID } from "./types";

export const ordersApi = {
  list: (signal?: AbortSignal) => api.get<Order[]>("/orders", signal),
  get: (id: UUID, signal?: AbortSignal) => api.get<Order>(`/orders/${encodeURIComponent(id)}`, signal),
  create: (input: OrderInput) => api.post<Order>("/orders", input),
  update: (id: UUID, input: OrderInput) => api.put<Order>(`/orders/${encodeURIComponent(id)}`, input),
  remove: (id: UUID) => api.delete<Order>(`/orders/${encodeURIComponent(id)}`),
};
