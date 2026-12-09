"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { AlertCircle, Info, Loader2, LogIn } from "lucide-react";

import { authApi } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/** Only allow redirects to paths on this site. */
function safeNext(value: string | null): string {
  if (!value || !value.startsWith("/") || value.startsWith("//") || value.startsWith("/login")) return "/";
  return value;
}

interface FieldErrors {
  email?: string;
  password?: string;
}

function validate(email: string, password: string): FieldErrors {
  const errors: FieldErrors = {};
  if (!email) errors.email = "Email is required.";
  else if (!EMAIL_PATTERN.test(email)) errors.email = "Enter a valid email address.";
  if (!password) errors.password = "Password is required.";
  else if (password.length < 8) errors.password = "Password must be at least 8 characters.";
  else if (password.length > 128) errors.password = "Password must be at most 128 characters.";
  return errors;
}

export default function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const reason = searchParams.get("reason");

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [error, setError] = useState<string | null>(null);
  const { pending: submitting, acquire, release } = useSubmitLock();

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    const trimmedEmail = email.trim();
    const errors = validate(trimmedEmail, password);
    setFieldErrors(errors);
    setError(null);
    if (Object.keys(errors).length > 0) return;

    if (!acquire()) return;
    try {
      await authApi.login(trimmedEmail, password);
      setPassword("");
      router.replace(safeNext(searchParams.get("next")));
      router.refresh();
    } catch (caught) {
      setPassword("");
      if (caught instanceof ApiError && caught.status === 422) {
        setError("Enter a valid email address and a password of 8 to 128 characters.");
      } else {
        setError(caught instanceof ApiError ? caught.message : "Sign-in failed. Please try again.");
      }
      release();
    }
  };

  const inputClass = (invalid: boolean) =>
    `mt-1 w-full rounded-lg border px-3 py-2.5 text-sm text-slate-900 outline-none focus:ring-2 focus:ring-blue-500 ${
      invalid ? "border-red-400" : "border-slate-200"
    }`;

  return (
    <form onSubmit={handleSubmit} noValidate className="space-y-5">
      {reason === "expired" && !error && (
        <div className="flex gap-2 rounded-lg bg-amber-50 border border-amber-200 p-3 text-sm text-amber-800" role="status">
          <Info size={18} className="shrink-0" />
          Your session has expired. Please sign in again.
        </div>
      )}
      {reason === "signed-out" && !error && (
        <div className="flex gap-2 rounded-lg bg-slate-50 border border-slate-200 p-3 text-sm text-slate-700" role="status">
          <Info size={18} className="shrink-0" />
          You have been signed out.
        </div>
      )}
      {error && (
        <div className="flex gap-2 rounded-lg bg-red-50 border border-red-200 p-3 text-sm text-red-700" role="alert">
          <AlertCircle size={18} className="shrink-0" />
          {error}
        </div>
      )}

      <div>
        <label htmlFor="email" className="text-sm font-medium text-slate-700">
          Email
        </label>
        <input
          id="email"
          type="email"
          autoComplete="username"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          aria-invalid={Boolean(fieldErrors.email)}
          aria-describedby={fieldErrors.email ? "email-error" : undefined}
          className={inputClass(Boolean(fieldErrors.email))}
        />
        {fieldErrors.email && (
          <p id="email-error" className="mt-1 text-xs text-red-600">
            {fieldErrors.email}
          </p>
        )}
      </div>

      <div>
        <label htmlFor="password" className="text-sm font-medium text-slate-700">
          Password
        </label>
        <input
          id="password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          aria-invalid={Boolean(fieldErrors.password)}
          aria-describedby={fieldErrors.password ? "password-error" : undefined}
          className={inputClass(Boolean(fieldErrors.password))}
        />
        {fieldErrors.password && (
          <p id="password-error" className="mt-1 text-xs text-red-600">
            {fieldErrors.password}
          </p>
        )}
      </div>

      <button
        type="submit"
        disabled={submitting}
        className="w-full flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
      >
        {submitting ? <Loader2 size={18} className="animate-spin" /> : <LogIn size={18} />}
        {submitting ? "Signing in..." : "Sign in"}
      </button>
    </form>
  );
}
