import { api } from "./client";
import type { Page, RoleInfo, RolesChange, UserAccount, UserQuery } from "./types";

/** Account administration. Administrators only; the API enforces this. */
export const usersApi = {
  list: (query: UserQuery = {}, signal?: AbortSignal) => {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== "") params.set(key, String(value));
    }
    const search = params.toString();
    return api.get<Page<UserAccount>>(search ? `/users?${search}` : "/users", signal);
  },
  roles: (signal?: AbortSignal) => api.get<RoleInfo[]>("/users/roles", signal),
  /** Replace the user's roles; the response lists what was assigned and revoked. */
  setRoles: (id: string, roles: string[]) => api.put<RolesChange>(`/users/${id}/roles`, { roles }),
  setActive: (id: string, isActive: boolean) => api.put<UserAccount>(`/users/${id}/status`, { is_active: isActive }),
};
