import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import LoginForm from "./LoginForm";

export const metadata: Metadata = {
  title: "Sign in | NexaSales",
};

export default function LoginPage() {
  return (
    <div className="min-h-screen w-full bg-slate-50 flex">
      <aside className="hidden lg:flex lg:w-[420px] shrink-0 bg-slate-950 text-white flex-col justify-between p-10">
        <div>
          <h1 className="text-3xl font-bold">
            Nexa<span className="text-blue-500">Sales</span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">Enterprise Intelligence</p>
        </div>
        <p className="text-sm text-slate-400">
          Customers, products and orders in one place, backed by your NexaSales database.
        </p>
      </aside>

      <main className="flex-1 flex items-center justify-center p-6">
        <div className="w-full max-w-md bg-white rounded-xl border border-slate-200 shadow-sm p-8">
          <div className="lg:hidden mb-6">
            <h1 className="text-2xl font-bold text-slate-900">
              Nexa<span className="text-blue-600">Sales</span>
            </h1>
          </div>
          <h2 className="text-xl font-bold text-slate-900">Sign in</h2>
          <p className="text-sm text-slate-500 mt-1 mb-6">Use your NexaSales account to continue.</p>

          <Suspense fallback={<div className="h-64" aria-hidden />}>
            <LoginForm />
          </Suspense>

          <p className="mt-6 text-center text-sm text-slate-500">
            New to NexaSales?{" "}
            <Link href="/register" className="font-medium text-blue-600 hover:text-blue-700">
              Create an account
            </Link>
          </p>
        </div>
      </main>
    </div>
  );
}
