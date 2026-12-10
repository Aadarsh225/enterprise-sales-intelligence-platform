/**
 * Permission names as stored in the backend's `permissions` table and reported
 * by GET /auth/me. The frontend only uses them to hide controls the user cannot
 * use; the backend enforces every rule and answers 403 regardless of the UI.
 */
export type Resource = "customer" | "product" | "order" | "employee" | "target";
export type Action = "create" | "read" | "update" | "delete";
export type PermissionName = `${Resource}:${Action}`;

export function hasPermission(permissions: readonly string[] | undefined, permission: PermissionName): boolean {
  return Boolean(permissions?.includes(permission));
}
