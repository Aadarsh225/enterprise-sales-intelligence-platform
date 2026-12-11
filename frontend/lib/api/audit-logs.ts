import { api } from "./client";
import type { AuditLogPage, AuditLogQuery } from "./types";

export const auditLogsApi = {
  /** Administrators only; newest first. */
  list: (query: AuditLogQuery = {}, signal?: AbortSignal) => {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== "") params.set(key, String(value));
    }
    const search = params.toString();
    return api.get<AuditLogPage>(search ? `/audit-logs?${search}` : "/audit-logs", signal);
  },
};
