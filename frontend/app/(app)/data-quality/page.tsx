"use client";

import { useMemo, useState } from "react";
import { CheckCircle2 } from "lucide-react";

import SessionGate from "@/components/auth/SessionGate";
import ListToolbar from "@/components/ui/ListToolbar";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { dataQualityApi } from "@/lib/api/data-quality";
import type { QualityCheck } from "@/lib/api/types";
import { formatNumber } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";

const ENTITY_LABELS: Record<string, string> = {
  customers: "Customers",
  products: "Products",
  inventory: "Inventory",
  orders: "Orders",
  employees: "Employees",
};

const SEVERITY_STYLES = {
  error: "bg-red-50 text-red-700",
  warning: "bg-amber-50 text-amber-700",
} as const;

function CheckRow({ check }: { check: QualityCheck }) {
  return (
    <li className="p-4" data-testid="quality-check" data-check={check.id} data-passed={check.passed}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-sm font-semibold text-slate-900 flex items-center gap-2">
            {check.passed ? (
              <CheckCircle2 size={16} className="text-emerald-600" aria-label="Passed" />
            ) : (
              <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${SEVERITY_STYLES[check.severity]}`}>
                {check.severity === "error" ? "Error" : "Warning"}
              </span>
            )}
            {check.title}
          </p>
          <p className="mt-1 text-xs text-slate-500">{check.description}</p>
        </div>
        <p className="text-sm text-slate-700" data-testid="quality-count">
          {formatNumber(check.failing)} of {formatNumber(check.examined)}
        </p>
      </div>
      {check.sample.length > 0 && (
        <ul className="mt-2 ml-6 list-disc text-sm text-slate-700">
          {check.sample.map((item) => (
            <li key={item.id}>{item.label}</li>
          ))}
          {check.failing > check.sample.length && (
            <li className="list-none text-xs text-slate-500">and {formatNumber(check.failing - check.sample.length)} more</li>
          )}
        </ul>
      )}
    </li>
  );
}

/** Rule checks over the live data, grouped by entity, with examples to fix. */
function DataQuality() {
  const quality = useApiData(dataQualityApi.report);
  const [onlyFailing, setOnlyFailing] = useState(false);

  const groups = useMemo(() => {
    const map = new Map<string, QualityCheck[]>();
    for (const check of quality.data?.checks ?? []) {
      if (onlyFailing && check.passed) continue;
      map.set(check.entity, [...(map.get(check.entity) ?? []), check]);
    }
    return [...map.entries()];
  }, [quality.data, onlyFailing]);

  const summary = quality.data?.summary;

  return (
    <div className="space-y-6">
      <ListToolbar
        title="Data quality"
        subtitle={summary ? `${summary.passed} of ${summary.checks} checks passed` : "Checks on your business data"}
        onRefresh={quality.reload}
        refreshing={quality.loading}
      />

      {quality.loading && !quality.data ? (
        <LoadingState label="Running checks..." />
      ) : quality.error && !quality.data ? (
        <ErrorState error={quality.error} onRetry={quality.reload} />
      ) : summary ? (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {[
              ["Checks passed", `${summary.passed}/${summary.checks}`, "quality-passed"],
              ["Checks failing", summary.failed, "quality-failed"],
              ["Records with errors", summary.errors, "quality-errors"],
              ["Records with warnings", summary.warnings, "quality-warnings"],
            ].map(([label, value, testId]) => (
              <div key={label} className="bg-white rounded-xl border border-slate-200 shadow-sm p-4">
                <p className="text-xs text-slate-500">{label}</p>
                <p className="mt-1 text-xl font-semibold text-slate-900" data-testid={testId}>
                  {value}
                </p>
              </div>
            ))}
          </div>

          <label className="inline-flex items-center gap-2 text-sm text-slate-700">
            <input id="only-failing" type="checkbox" checked={onlyFailing} onChange={(e) => setOnlyFailing(e.target.checked)} />
            Show failing checks only
          </label>

          {groups.length === 0 ? (
            <p className="text-sm text-slate-600">Every check passed.</p>
          ) : (
            groups.map(([entity, checks]) => (
              <section key={entity} className="bg-white rounded-xl border border-slate-200 shadow-sm" aria-label={ENTITY_LABELS[entity] ?? entity}>
                <h3 className="px-4 pt-4 text-sm font-semibold text-slate-900">{ENTITY_LABELS[entity] ?? entity}</h3>
                <ul className="divide-y divide-slate-100">
                  {checks.map((check) => (
                    <CheckRow key={check.id} check={check} />
                  ))}
                </ul>
              </section>
            ))
          )}
          <p className="text-xs text-slate-400">
            Counts are records failing each rule out of the records it examines. Examples are limited to five per check.
          </p>
        </>
      ) : null}
    </div>
  );
}

export default function DataQualityPage() {
  return (
    <SessionGate>
      <DataQuality />
    </SessionGate>
  );
}
