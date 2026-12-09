import type { ReactNode } from "react";
import { RefreshCw, Search } from "lucide-react";

interface ListToolbarProps {
  title: string;
  subtitle: string;
  /** Omit search, onSearch and searchLabel for pages without a searchable list. */
  search?: string;
  onSearch?: (value: string) => void;
  searchLabel?: string;
  onRefresh: () => void;
  refreshing: boolean;
  actions?: ReactNode;
}

/** Page heading with search, refresh and primary actions for list pages. */
export default function ListToolbar({ title, subtitle, search, onSearch, searchLabel, onRefresh, refreshing, actions }: ListToolbarProps) {
  return (
    <section className="flex flex-col lg:flex-row lg:items-end lg:justify-between gap-4">
      <div>
        <h2 className="text-2xl font-bold text-slate-900">{title}</h2>
        <p className="text-sm text-slate-500 mt-1">{subtitle}</p>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        {onSearch && (
          <div className="flex items-center gap-2 bg-white border border-slate-200 rounded-lg px-3 py-2">
            <Search size={16} className="text-slate-400" />
            <input
              type="search"
              value={search ?? ""}
              onChange={(e) => onSearch(e.target.value)}
              placeholder={searchLabel}
              aria-label={searchLabel}
              className="bg-transparent outline-none text-sm w-44"
            />
          </div>
        )}
        <button
          onClick={onRefresh}
          disabled={refreshing}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
        >
          <RefreshCw size={15} className={refreshing ? "animate-spin" : undefined} />
          Refresh
        </button>
        {actions}
      </div>
    </section>
  );
}
