import { api } from "./client";
import type { Employee, EmployeeInput, UUID } from "./types";

export const employeesApi = {
  list: (signal?: AbortSignal) => api.get<Employee[]>("/employees", signal),
  get: (id: UUID, signal?: AbortSignal) => api.get<Employee>(`/employees/${encodeURIComponent(id)}`, signal),
  create: (input: EmployeeInput) => api.post<Employee>("/employees", input),
  update: (id: UUID, input: EmployeeInput) => api.put<Employee>(`/employees/${encodeURIComponent(id)}`, input),
  remove: (id: UUID) => api.delete<Employee>(`/employees/${encodeURIComponent(id)}`),
};