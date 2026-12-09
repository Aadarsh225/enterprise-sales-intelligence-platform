"use client";

import { ShieldAlert } from "lucide-react";

import { useAuth } from "./AuthProvider";

/** Explains why every request is refused when the account has no active role. */
export default function NoRoleNotice() {
  const { user } = useAuth();
  if (!user || user.roles.length > 0) return null;
  return (
    <div className="mb-6 flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800" role="status">
      <ShieldAlert size={18} className="mt-0.5 shrink-0" />
      <p>
        Your account has no role assigned, so business data is not available to you yet. Ask an administrator to assign you a
        role, then sign in again.
      </p>
    </div>
  );
}
