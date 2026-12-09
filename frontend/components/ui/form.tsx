import type { ButtonHTMLAttributes, ReactNode } from "react";
import { AlertCircle } from "lucide-react";

export function inputClass(invalid = false): string {
  return `mt-1 w-full rounded-lg border bg-white px-3 py-2 text-sm text-slate-900 outline-none focus:ring-2 focus:ring-blue-500 disabled:bg-slate-50 ${
    invalid ? "border-red-400" : "border-slate-200"
  }`;
}

interface FieldProps {
  id: string;
  label: string;
  error?: string;
  hint?: string;
  required?: boolean;
  children: ReactNode;
  className?: string;
}

/** Label + control + hint/error. Give the control id={id} and aria-describedby={`${id}-msg`}. */
export function Field({ id, label, error, hint, required, children, className }: FieldProps) {
  return (
    <div className={className}>
      <label htmlFor={id} className="text-sm font-medium text-slate-700">
        {label}
        {required && <span className="text-red-500"> *</span>}
      </label>
      {children}
      {(error || hint) && (
        <p id={`${id}-msg`} className={`mt-1 text-xs ${error ? "text-red-600" : "text-slate-500"}`}>
          {error ?? hint}
        </p>
      )}
    </div>
  );
}

export function FormError({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <div className="mb-4 flex gap-2 rounded-lg bg-red-50 border border-red-200 p-3 text-sm text-red-700" role="alert">
      <AlertCircle size={18} className="shrink-0" />
      {message}
    </div>
  );
}

const VARIANTS = {
  primary: "bg-blue-600 text-white hover:bg-blue-700 border border-blue-600",
  secondary: "bg-white text-slate-700 hover:bg-slate-50 border border-slate-200",
  danger: "bg-red-600 text-white hover:bg-red-700 border border-red-600",
};

export function Button({
  variant = "primary",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: keyof typeof VARIANTS }) {
  return (
    <button
      type="button"
      {...props}
      className={`inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-60 disabled:cursor-not-allowed ${VARIANTS[variant]} ${className}`}
    />
  );
}

/** Trim a text input; empty becomes null (the backend's "not provided"). */
export function optional(value: string): string | null {
  const trimmed = value.trim();
  return trimmed === "" ? null : trimmed;
}

export const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
export const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
/** Positive amount with at most two decimal places (NUMERIC(12,2)). */
export const MONEY_PATTERN = /^\d{1,10}(\.\d{1,2})?$/;
