import { api } from "./client";
import type { Department, DepartmentInput, UUID } from "./types";

export const departmentsApi = {
  list: (signal?: AbortSignal) => api.get<Department[]>("/departments", signal),
  get: (id: UUID, signal?: AbortSignal) => api.get<Department>(`/departments/${encodeURIComponent(id)}`, signal),
  create: (input: DepartmentInput) => api.post<Department>("/departments", input),
  update: (id: UUID, input: DepartmentInput) => api.put<Department>(`/departments/${encodeURIComponent(id)}`, input),
  remove: (id: UUID) => api.delete<Department>(`/departments/${encodeURIComponent(id)}`),
};