interface PagerProps {
  offset: number;
  limit: number;
  total: number;
  busy?: boolean;
  /** Names the list for screen readers, e.g. "Customers". */
  label: string;
  onChange: (offset: number) => void;
}

/** "Showing 1–25 of 80" with Previous / Next, for lists paged on the server. */
export default function Pager({ offset, limit, total, busy = false, label, onChange }: PagerProps) {
  if (total === 0) return null;
  const first = offset + 1;
  const last = Math.min(offset + limit, total);
  const button =
    "rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50";
  return (
    <nav className="flex items-center justify-between text-sm text-slate-600" aria-label={`${label} pages`}>
      <p data-testid="pager-range">
        Showing {first}–{last} of {total}
      </p>
      <div className="flex gap-2">
        <button type="button" className={button} disabled={busy || offset === 0} onClick={() => onChange(Math.max(0, offset - limit))}>
          Previous
        </button>
        <button type="button" className={button} disabled={busy || last >= total} onClick={() => onChange(offset + limit)}>
          Next
        </button>
      </div>
    </nav>
  );
}
