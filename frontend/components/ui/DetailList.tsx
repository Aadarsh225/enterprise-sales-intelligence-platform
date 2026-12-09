import type { ReactNode } from "react";

/** A two-column list of label/value pairs for record details. */
export default function DetailList({ items }: { items: { label: string; value: ReactNode }[] }) {
  return (
    <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-4">
      {items.map((item) => (
        <div key={item.label} className="min-w-0">
          <dt className="text-xs font-medium uppercase text-slate-500">{item.label}</dt>
          <dd className="mt-1 text-sm text-slate-900 break-words">{item.value ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}
