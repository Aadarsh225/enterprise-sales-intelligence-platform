"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import { AlertCircle, CheckCircle2, Loader2, UserPlus } from "lucide-react";

import { authApi } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

interface Values {
  first_name: string;
  last_name: string;
  email: string;
  password: string;
  confirm: string;
}

type FieldErrors = Partial<Record<keyof Values, string>>;

const EMPTY: Values = { first_name: "", last_name: "", email: "", password: "", confirm: "" };

/** The same rules as the API (app/schemas/user.py), checked before sending. */
function validate(values: Values): FieldErrors {
  const errors: FieldErrors = {};
  for (const [field, label] of [["first_name", "First name"], ["last_name", "Last name"]] as const) {
    const value = values[field].trim();
    if (!value) errors[field] = `${label} is required.`;
    else if (value.length < 2) errors[field] = `${label} must be at least 2 characters.`;
    else if (value.length > 100) errors[field] = `${label} must be at most 100 characters.`;
  }
  const email = values.email.trim();
  if (!email) errors.email = "Email is required.";
  else if (!EMAIL_PATTERN.test(email)) errors.email = "Enter a valid email address.";
  if (!values.password) errors.password = "Password is required.";
  else if (values.password.length < 8) errors.password = "Password must be at least 8 characters.";
  else if (values.password.length > 128) errors.password = "Password must be at most 128 characters.";
  if (!errors.password && values.confirm !== values.password) errors.confirm = "The passwords do not match.";
  return errors;
}

const FIELDS: { name: keyof Values; label: string; type: string; autoComplete: string }[] = [
  { name: "first_name", label: "First name", type: "text", autoComplete: "given-name" },
  { name: "last_name", label: "Last name", type: "text", autoComplete: "family-name" },
  { name: "email", label: "Email", type: "email", autoComplete: "email" },
  { name: "password", label: "Password", type: "password", autoComplete: "new-password" },
  { name: "confirm", label: "Repeat password", type: "password", autoComplete: "new-password" },
];

export default function RegisterForm() {
  const [values, setValues] = useState<Values>(EMPTY);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<string | null>(null);
  const { pending: submitting, acquire, release } = useSubmitLock();

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const errors = validate(values);
    setFieldErrors(errors);
    setError(null);
    if (Object.keys(errors).length > 0) return;

    if (!acquire()) return;
    const email = values.email.trim();
    try {
      await authApi.register({
        first_name: values.first_name.trim(),
        last_name: values.last_name.trim(),
        email,
        password: values.password,
      });
      setValues(EMPTY);
      setCreated(email);
    } catch (caught) {
      setValues((previous) => ({ ...previous, password: "", confirm: "" }));
      if (caught instanceof ApiError && caught.status === 409) {
        setFieldErrors({ email: "An account with this email already exists. Sign in instead." });
      } else {
        setError(caught instanceof ApiError ? caught.message : "Account creation failed. Please try again.");
      }
    } finally {
      release();
    }
  };

  if (created) {
    return (
      <div className="space-y-5" data-testid="register-success">
        <div className="flex gap-2 rounded-lg bg-emerald-50 border border-emerald-200 p-3 text-sm text-emerald-800" role="status">
          <CheckCircle2 size={18} className="shrink-0" />
          <div>
            <p className="font-semibold">Account created for {created}.</p>
            <p className="mt-1">
              You can sign in now. An administrator must give your account a role before you can see business data.
            </p>
          </div>
        </div>
        <Link
          href="/login"
          className="w-full flex items-center justify-center rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700"
        >
          Go to sign in
        </Link>
      </div>
    );
  }

  const inputClass = (invalid: boolean) =>
    `mt-1 w-full rounded-lg border px-3 py-2.5 text-sm text-slate-900 outline-none focus:ring-2 focus:ring-blue-500 ${
      invalid ? "border-red-400" : "border-slate-200"
    }`;

  return (
    <form onSubmit={handleSubmit} noValidate className="space-y-4">
      {error && (
        <div className="flex gap-2 rounded-lg bg-red-50 border border-red-200 p-3 text-sm text-red-700" role="alert">
          <AlertCircle size={18} className="shrink-0" />
          {error}
        </div>
      )}

      {FIELDS.map((field) => {
        const message = fieldErrors[field.name];
        return (
          <div key={field.name}>
            <label htmlFor={`register-${field.name}`} className="text-sm font-medium text-slate-700">
              {field.label}
            </label>
            <input
              id={`register-${field.name}`}
              type={field.type}
              autoComplete={field.autoComplete}
              value={values[field.name]}
              onChange={(e) => setValues((previous) => ({ ...previous, [field.name]: e.target.value }))}
              aria-invalid={Boolean(message)}
              aria-describedby={message ? `register-${field.name}-error` : undefined}
              className={inputClass(Boolean(message))}
            />
            {message && (
              <p id={`register-${field.name}-error`} className="mt-1 text-xs text-red-600">
                {message}
              </p>
            )}
          </div>
        );
      })}

      <button
        type="submit"
        disabled={submitting}
        className="w-full flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
      >
        {submitting ? <Loader2 size={18} className="animate-spin" /> : <UserPlus size={18} />}
        {submitting ? "Creating account..." : "Create account"}
      </button>
    </form>
  );
}
