"use client";

import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { authApi, type CurrentUser } from "@/lib/api/auth";
import { ApiError, UNAUTHORIZED_EVENT } from "@/lib/api/client";
import { hasPermission, type PermissionName } from "@/lib/auth/permissions";

type AuthState =
  | { status: "loading"; user: null; error: null }
  | { status: "authenticated"; user: CurrentUser; error: null }
  | { status: "error"; user: null; error: string };

interface AuthContextValue {
  state: AuthState;
  user: CurrentUser | null;
  /** UI hint only: whether /auth/me granted the permission. The backend still enforces it. */
  can: (permission: PermissionName) => boolean;
  logout: () => Promise<void>;
  reload: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function currentPath(): string {
  return `${window.location.pathname}${window.location.search}`;
}

/**
 * Confirms the session with GET /auth/me (verified by the backend against
 * PostgreSQL) and ends it on any 401 from the API.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [state, setState] = useState<AuthState>({ status: "loading", user: null, error: null });
  const [attempt, setAttempt] = useState(0);

  const sendToLogin = useCallback(
    (reason: "expired" | "signed-out") => {
      const params = new URLSearchParams({ reason });
      if (reason === "expired") params.set("next", currentPath());
      router.replace(`/login?${params.toString()}`);
    },
    [router],
  );

  useEffect(() => {
    const controller = new AbortController();
    authApi
      .me(controller.signal)
      .then((user) => setState({ status: "authenticated", user, error: null }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        // 401 is handled by the UNAUTHORIZED_EVENT listener below.
        if (error instanceof ApiError && error.status === 401) return;
        const message = error instanceof ApiError ? error.message : "Unable to verify your session.";
        setState({ status: "error", user: null, error: message });
      });
    return () => controller.abort();
  }, [attempt]);

  useEffect(() => {
    const onUnauthorized = () => sendToLogin("expired");
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, [sendToLogin]);

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } finally {
      sendToLogin("signed-out");
    }
  }, [sendToLogin]);

  const reload = useCallback(() => {
    setState({ status: "loading", user: null, error: null });
    setAttempt((n) => n + 1);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      state,
      user: state.user,
      can: (permission: PermissionName) => hasPermission(state.user?.permissions, permission),
      logout,
      reload,
    }),
    [state, logout, reload],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside <AuthProvider>");
  return context;
}

/** The signed-in user; only call inside content rendered after authentication. */
export function useCurrentUser(): CurrentUser {
  const { user } = useAuth();
  if (!user) throw new Error("useCurrentUser called before authentication completed");
  return user;
}
