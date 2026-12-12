import { api } from "./client";
import type { ImportInput, ImportListItem, ImportResource, ImportResult, ImportTemplate, Page, UUID } from "./types";

export const importsApi = {
  list: (limit: number, offset: number, signal?: AbortSignal) =>
    api.get<Page<ImportListItem>>(`/imports?limit=${limit}&offset=${offset}`, signal),
  get: (id: UUID, signal?: AbortSignal) => api.get<ImportResult>(`/imports/${encodeURIComponent(id)}`, signal),
  template: (resource: ImportResource, signal?: AbortSignal) =>
    api.get<ImportTemplate>(`/imports/templates/${resource}`, signal),
  /** Validates only unless input.dry_run is false. */
  run: (resource: ImportResource, input: ImportInput) => api.post<ImportResult>(`/imports/${resource}`, input),
};
