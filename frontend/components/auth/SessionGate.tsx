"use client";

import type { ReactNode } from "react";
import { AlertTriangle, Loader2 } from "lucide-react";

import { useAuth } from "./AuthProvider";

/**
 * Renders page content only after /auth/me has confirmed the session.
 * Pages use this (rather than the layout) so the layout always renders its
 * children, as instant-navigation validation requires.
 */
export default function SessionGate({ children }: { children: ReactNode }) {
  const { state, reload } = useAuth();

  if (state.status === "authenticated") return <>{children}</>;

  if (state.status === "error") {
    return (
      <div className="max-w-lg mx-auto mt-16 bg-white border border-red-200 rounded-xl p-6 text-center" role="alert">
        <AlertTriangle className="mx-auto text-red-500" size={28} />
        <p className="mt-3 font-semibold text-slate-900">We could not verify your session</p>
        <p className="mt-1 text-sm text-slate-500">{state.error}</p>
        <button
          onClick={reload}
          className="mt-4 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
        >
          Try again
        </button>
      </div>
    );
  }

  return (
    <div className="flex items-center justify-center gap-3 py-24 text-slate-500" role="status">
      <Loader2 size={20} className="animate-spin" />
      <span className="text-sm">Verifying your session...</span>
    </div>
  );
}
