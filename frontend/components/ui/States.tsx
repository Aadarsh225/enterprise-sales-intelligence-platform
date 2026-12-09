import type { ReactNode } from "react";
import { AlertTriangle, Inbox, Loader2, Lock, RefreshCw } from "lucide-react";

import type { ApiError } from "@/lib/api/client";

export function LoadingState({ label = "Loading..." }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-3 py-12 text-slate-500" role="status">
      <Loader2 size={20} className="animate-spin" />
      <span className="text-sm">{label}</span>
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: ApiError | string; onRetry?: () => void }) {
  const message = typeof error === "string" ? error : error.message;
  const forbidden = typeof error !== "string" && error.status === 403;
  const Icon = forbidden ? Lock : AlertTriangle;
  return (
    <div className="flex flex-col items-center justify-center text-center py-12 px-4" role="alert">
      <Icon size={26} className={forbidden ? "text-slate-400" : "text-red-500"} />
      <p className="mt-3 text-sm font-medium text-slate-800">{forbidden ? "Access restricted" : "Could not load data"}</p>
      <p className="mt-1 text-sm text-slate-500 max-w-md">{message}</p>
      {onRetry && !forbidden && (
        <button
          onClick={onRetry}
          className="mt-4 inline-flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw size={15} />
          Try again
        </button>
      )}
    </div>
  );
}

export function EmptyState({ title, description, action }: { title: string; description?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-12 px-4">
      <Inbox size={26} className="text-slate-300" />
      <p className="mt-3 text-sm font-medium text-slate-800">{title}</p>
      {description && <p className="mt-1 text-sm text-slate-500 max-w-md">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
