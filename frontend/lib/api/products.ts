import { api } from "./client";
import type { Product, ProductInput, UUID } from "./types";

export const productsApi = {
  list: (signal?: AbortSignal) => api.get<Product[]>("/products", signal),
  get: (id: UUID, signal?: AbortSignal) => api.get<Product>(`/products/${encodeURIComponent(id)}`, signal),
  create: (input: ProductInput) => api.post<Product>("/products", input),
  update: (id: UUID, input: ProductInput) => api.put<Product>(`/products/${encodeURIComponent(id)}`, input),
  remove: (id: UUID) => api.delete<Product>(`/products/${encodeURIComponent(id)}`),
};
