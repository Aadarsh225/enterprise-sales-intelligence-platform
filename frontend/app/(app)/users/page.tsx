"use client";

import { useCallback, useDeferredValue, useState } from "react";

import { useAuth } from "@/components/auth/AuthProvider";
import SessionGate from "@/components/auth/SessionGate";
import ConfirmDialog from "@/components/ui/ConfirmDialog";
import ListToolbar from "@/components/ui/ListToolbar";
import Modal from "@/components/ui/Modal";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { useToast } from "@/components/ui/Toast";
import { Button, FormError } from "@/components/ui/form";
import { ApiError } from "@/lib/api/client";
import type { RoleInfo, UserAccount } from "@/lib/api/types";
import { usersApi } from "@/lib/api/users";
import { formatDate } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";

const PAGE_SIZE = 25;
const selectClass = "rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700";

type Dialog = { kind: "none" } | { kind: "roles"; user: UserAccount } | { kind: "status"; user: UserAccount };

function message(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong. Please try again.";
}

function fullName(user: UserAccount): string {
  return `${user.first_name} ${user.last_name}`.trim() || user.email;
}

function RolesDialog({
  user,
  roles,
  onSaved,
  onClose,
}: {
  user: UserAccount;
  roles: RoleInfo[];
  onSaved: (text: string) => void;
  onClose: () => void;
}) {
  const [chosen, setChosen] = useState<Set<string>>(() => new Set(user.roles));
  const [error, setError] = useState<string | null>(null);
  const { pending, acquire, release } = useSubmitLock();

  const toggle = (name: string) =>
    setChosen((current) => {
      const next = new Set(current);
      if (next.has(name)) next.delete(name);
      else next.add(name);
      return next;
    });

  const save = async () => {
    if (!acquire()) return;
    setError(null);
    try {
      const result = await usersApi.setRoles(user.id, Array.from(chosen).sort());
      const parts = [
        result.assigned.length ? `added ${result.assigned.join(", ")}` : "",
        result.revoked.length ? `removed ${result.revoked.join(", ")}` : "",
      ].filter(Boolean);
      onSaved(parts.length ? `Roles for ${user.email}: ${parts.join("; ")}.` : `Roles for ${user.email} are unchanged.`);
    } catch (err) {
      setError(message(err));
    } finally {
      release();
    }
  };

  return (
    <Modal
      title="Edit roles"
      description={`${fullName(user)} · ${user.email}`}
      onClose={onClose}
      locked={pending}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={pending}>
            Cancel
          </Button>
          <Button onClick={save} disabled={pending}>
            {pending ? "Saving..." : "Save roles"}
          </Button>
        </>
      }
    >
      <fieldset className="space-y-3">
        <legend className="sr-only">Roles</legend>
        {roles.map((role) => (
          <label key={role.name} className="flex items-start gap-3 rounded-lg border border-slate-200 p-3 hover:bg-slate-50">
            <input
              type="checkbox"
              className="mt-1"
              checked={chosen.has(role.name)}
              onChange={() => toggle(role.name)}
              disabled={pending}
              data-testid={`role-${role.name}`}
            />
            <span>
              <span className="block text-sm font-medium text-slate-800">{role.name}</span>
              {role.description && <span className="block text-xs text-slate-500">{role.description}</span>}
            </span>
          </label>
        ))}
        <p className="text-xs text-slate-500">
          Changes take effect on the user&apos;s next request and are recorded in the audit log. A user without a role
          can sign in but cannot open any business data.
        </p>
      </fieldset>
      <FormError message={error} />
    </Modal>
  );
}

/**
 * Account administration for administrators: find accounts, change their roles
 * and switch them on or off. The API enforces every rule (only ADMIN, never
 * remove your own ADMIN role or the last active administrator).
 */
function Users() {
  const { user: me } = useAuth();
  const toast = useToast();
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search.trim());
  const [role, setRole] = useState("");
  const [status, setStatus] = useState<"" | "active" | "inactive">("");
  const [offset, setOffset] = useState(0);
  const [dialog, setDialog] = useState<Dialog>({ kind: "none" });
  const [statusError, setStatusError] = useState<string | null>(null);
  const statusLock = useSubmitLock();

  const roles = useApiData(useCallback((signal: AbortSignal) => usersApi.roles(signal), []));
  const loader = useCallback(
    (signal: AbortSignal) =>
      usersApi.list(
        {
          search: deferredSearch || undefined,
          role: role || undefined,
          is_active: status === "" ? undefined : status === "active",
          limit: PAGE_SIZE,
          offset,
        },
        signal,
      ),
    [deferredSearch, role, status, offset],
  );
  const users = useApiData(loader);

  const page = users.data;
  const total = page?.total ?? 0;
  const shown = page?.offset ?? 0;
  const first = total === 0 ? 0 : shown + 1;
  const last = Math.min(shown + PAGE_SIZE, total);
  const busy = users.loading || (page !== undefined && page.offset !== offset);
  const filtered = Boolean(deferredSearch || role || status);

  const close = () => {
    setDialog({ kind: "none" });
    setStatusError(null);
  };

  const toggleActive = async (user: UserAccount) => {
    if (!statusLock.acquire()) return;
    setStatusError(null);
    try {
      await usersApi.setActive(user.id, !user.is_active);
      toast.success(`${user.email} ${user.is_active ? "deactivated" : "activated"}.`);
      close();
      users.reload();
    } catch (err) {
      setStatusError(message(err));
    } finally {
      statusLock.release();
    }
  };

  return (
    <div className="space-y-6">
      <ListToolbar
        title="Users"
        subtitle={page ? `${total} account${total === 1 ? "" : "s"}` : "Accounts, roles and access"}
        search={search}
        onSearch={(value) => {
          setSearch(value);
          setOffset(0);
        }}
        searchLabel="Search by name or email"
        onRefresh={users.reload}
        refreshing={users.loading}
      />

      <div className="flex flex-wrap items-center gap-3">
        <select
          aria-label="Filter by role"
          className={selectClass}
          value={role}
          onChange={(e) => {
            setRole(e.target.value);
            setOffset(0);
          }}
        >
          <option value="">All roles</option>
          {(roles.data ?? []).map((r) => (
            <option key={r.name} value={r.name}>
              {r.name}
            </option>
          ))}
          <option value="NONE">No role</option>
        </select>
        <select
          aria-label="Filter by status"
          className={selectClass}
          value={status}
          onChange={(e) => {
            setStatus(e.target.value as "" | "active" | "inactive");
            setOffset(0);
          }}
        >
          <option value="">Any status</option>
          <option value="active">Active</option>
          <option value="inactive">Inactive</option>
        </select>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        {users.loading && !page ? (
          <LoadingState label="Loading users..." />
        ) : users.error && !page ? (
          <ErrorState error={users.error} onRetry={users.reload} />
        ) : !page || page.items.length === 0 ? (
          <EmptyState
            title={filtered ? "No matching accounts" : "No accounts yet"}
            description="People who create an account appear here without a role until you assign one."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-4">User</th>
                  <th className="px-6 py-4">Roles</th>
                  <th className="px-6 py-4">Status</th>
                  <th className="px-6 py-4">Created</th>
                  <th className="px-6 py-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {page.items.map((user) => {
                  const self = user.id === me?.sub;
                  return (
                    <tr key={user.id} className="hover:bg-slate-50" data-testid="user-row">
                      <td className="px-6 py-4 text-sm">
                        <p className="font-medium text-slate-800">
                          {fullName(user)}
                          {self && <span className="ml-2 text-xs font-normal text-slate-500">(you)</span>}
                        </p>
                        <p className="text-xs text-slate-500">{user.email}</p>
                      </td>
                      <td className="px-6 py-4">
                        {user.roles.length === 0 ? (
                          <span className="text-sm text-slate-500">No role</span>
                        ) : (
                          <div className="flex flex-wrap gap-1">
                            {user.roles.map((name) => (
                              <span key={name} className="rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-medium text-blue-700">
                                {name}
                              </span>
                            ))}
                          </div>
                        )}
                      </td>
                      <td className="px-6 py-4">
                        <span
                          className={`rounded-full px-3 py-1 text-xs font-medium ${
                            user.is_active ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-600"
                          }`}
                        >
                          {user.is_active ? "Active" : "Inactive"}
                        </span>
                      </td>
                      <td className="px-6 py-4 text-sm text-slate-600 whitespace-nowrap">{formatDate(user.created_at)}</td>
                      <td className="px-6 py-4 text-right whitespace-nowrap">
                        <button
                          type="button"
                          onClick={() => setDialog({ kind: "roles", user })}
                          disabled={!roles.data}
                          className="text-sm font-medium text-blue-600 hover:underline disabled:opacity-50"
                        >
                          Edit roles
                        </button>
                        <button
                          type="button"
                          onClick={() => setDialog({ kind: "status", user })}
                          disabled={self}
                          title={self ? "You cannot deactivate your own account" : undefined}
                          className="ml-4 text-sm font-medium text-slate-600 hover:underline disabled:opacity-50 disabled:no-underline"
                        >
                          {user.is_active ? "Deactivate" : "Activate"}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {page && total > 0 && (
        <div className="flex items-center justify-between text-sm text-slate-600">
          <p data-testid="users-range">
            Showing {first}–{last} of {total}
          </p>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={shown === 0 || busy}
              onClick={() => setOffset(Math.max(0, shown - PAGE_SIZE))}
              className="rounded-lg border border-slate-200 bg-white px-3 py-2 font-medium disabled:opacity-50"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={last >= total || busy}
              onClick={() => setOffset(shown + PAGE_SIZE)}
              className="rounded-lg border border-slate-200 bg-white px-3 py-2 font-medium disabled:opacity-50"
            >
              Next
            </button>
          </div>
        </div>
      )}

      {dialog.kind === "roles" && roles.data && (
        <RolesDialog
          user={dialog.user}
          roles={roles.data}
          onClose={close}
          onSaved={(text) => {
            toast.success(text);
            close();
            users.reload();
          }}
        />
      )}
      {dialog.kind === "status" && (
        <ConfirmDialog
          title={dialog.user.is_active ? "Deactivate account" : "Activate account"}
          message={
            dialog.user.is_active
              ? `${dialog.user.email} will no longer be able to sign in, and any open session stops working on its next request. Their records and history are kept.`
              : `${dialog.user.email} will be able to sign in again with their existing roles.`
          }
          confirmLabel={dialog.user.is_active ? "Deactivate" : "Activate"}
          busy={statusLock.pending}
          error={statusError}
          onConfirm={() => toggleActive(dialog.user)}
          onCancel={close}
        />
      )}
    </div>
  );
}

export default function UsersPage() {
  return (
    <SessionGate>
      <Users />
    </SessionGate>
  );
}
