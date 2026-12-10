import { api } from "./client";
import type { Payment, PaymentInput, PaymentUpdateInput, UUID } from "./types";

export const paymentsApi = {
  list: (signal?: AbortSignal) => api.get<Payment[]>("/payments", signal),
  listForOrder: (orderId: UUID, signal?: AbortSignal) =>
    api.get<Payment[]>(`/payments?order_id=${encodeURIComponent(orderId)}`, signal),
  get: (id: UUID, signal?: AbortSignal) => api.get<Payment>(`/payments/${encodeURIComponent(id)}`, signal),
  create: (input: PaymentInput) => api.post<Payment>("/payments", input),
  update: (id: UUID, input: PaymentUpdateInput) => api.put<Payment>(`/payments/${encodeURIComponent(id)}`, input),
  remove: (id: UUID) => api.delete<Payment>(`/payments/${encodeURIComponent(id)}`),
};
