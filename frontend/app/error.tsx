"use client";

import Link from "next/link";
import { AlertTriangle } from "lucide-react";

/** Last-resort boundary for unexpected rendering errors; API errors are handled where they occur. */
export default function ErrorPage({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <main className="min-h-screen flex flex-col items-center justify-center bg-slate-50 px-4 text-center" role="alert">
      <AlertTriangle size={28} className="text-red-500" />
      <h1 className="mt-3 text-xl font-bold text-slate-900">Something went wrong</h1>
      <p className="mt-2 text-sm text-slate-500">An unexpected error occurred while showing this page.</p>
      <div className="mt-6 flex gap-3">
        <button onClick={reset} className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700">
          Try again
        </button>
        <Link href="/" className="rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">
          Go to dashboard
        </Link>
      </div>
    </main>
  );
}
