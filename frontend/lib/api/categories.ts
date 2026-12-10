import { api } from "./client";
import type { Category, CategoryInput, UUID } from "./types";

export const categoriesApi = {
  list: (signal?: AbortSignal) => api.get<Category[]>("/categories", signal),
  get: (id: UUID, signal?: AbortSignal) => api.get<Category>(`/categories/${encodeURIComponent(id)}`, signal),
  create: (input: CategoryInput) => api.post<Category>("/categories", input),
  update: (id: UUID, input: CategoryInput) => api.put<Category>(`/categories/${encodeURIComponent(id)}`, input),
  remove: (id: UUID) => api.delete<Category>(`/categories/${encodeURIComponent(id)}`),
};
