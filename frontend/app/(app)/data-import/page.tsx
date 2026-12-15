"use client";

import { useCallback, useState, type ChangeEvent } from "react";
import { Download, FileUp, Loader2 } from "lucide-react";

import SessionGate from "@/components/auth/SessionGate";
import ListToolbar from "@/components/ui/ListToolbar";
import Pager from "@/components/ui/Pager";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { useToast } from "@/components/ui/Toast";
import { Button, FormError } from "@/components/ui/form";
import { ApiError } from "@/lib/api/client";
import { importsApi } from "@/lib/api/imports";
import type { ImportFileType, ImportResource, ImportResult, ImportStatus } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";
import { useSubmitLock } from "@/lib/hooks/useSubmitLock";

const PAGE_SIZE = 10;
/** Mirrors the backend limit on the file's text (a workbook counts as its base64 text). */
const MAX_CHARS = 2_000_000;
const XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

/** Base64 of a binary file, built in chunks so large files do not overflow the call stack. */
function toBase64(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  for (let start = 0; start < bytes.length; start += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(start, start + 0x8000));
  }
  return btoa(binary);
}

const RESOURCE_LABELS: Record<ImportResource, string> = { customers: "Customers", products: "Products" };

const STATUS_LABELS: Record<ImportStatus, string> = { VALIDATED: "Validated", IMPORTED: "Imported", REJECTED: "Rejected" };
const STATUS_STYLES: Record<ImportStatus, string> = {
  VALIDATED: "bg-blue-50 text-blue-700",
  IMPORTED: "bg-emerald-50 text-emerald-700",
  REJECTED: "bg-red-50 text-red-700",
};

const HINTS: Record<ImportResource, string> = {
  customers: "customer_type is BUSINESS or INDIVIDUAL. is_active accepts true/false or yes/no (default true).",
  products:
    "category is a category name and supplier a supplier code, both already in NexaSales. quantity_on_hand defaults to 0 and is recorded as opening stock.",
};

function ResultPanel({ result }: { result: ImportResult }) {
  return (
    <section aria-label="Import result" className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <span className={`px-3 py-1 rounded-full text-xs font-medium ${STATUS_STYLES[result.status]}`} data-testid="import-status">
          {STATUS_LABELS[result.status]}
        </span>
        <p className="text-sm text-slate-700">
          {result.file_name} · {RESOURCE_LABELS[result.resource_type]}
        </p>
      </div>
      <dl className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-sm">
        {[
          ["Rows", result.total_rows, "import-total"],
          ["Valid", result.valid_rows, "import-valid"],
          ["Rejected", result.rejected_rows, "import-rejected"],
          ["Imported", result.imported_rows, "import-imported"],
        ].map(([label, value, testId]) => (
          <div key={label} className="rounded-lg border border-slate-200 p-3">
            <dt className="text-xs text-slate-500">{label}</dt>
            <dd className="mt-1 text-lg font-semibold text-slate-900" data-testid={testId}>
              {value}
            </dd>
          </div>
        ))}
      </dl>
      {result.errors.length > 0 && (
        <div className="overflow-x-auto rounded-lg border border-slate-200">
          <table className="w-full text-left text-sm" aria-label="Row errors">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-3 py-2">Line</th>
                <th className="px-3 py-2">Column</th>
                <th className="px-3 py-2">Problem</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {result.errors.map((error, index) => (
                <tr key={`${error.row}-${error.field}-${index}`} data-testid="import-error">
                  <td className="px-3 py-2 text-slate-700">{error.row}</td>
                  <td className="px-3 py-2 font-mono text-xs text-slate-600">{error.field ?? "—"}</td>
                  <td className="px-3 py-2 text-slate-800">{error.message}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

/**
 * Upload a CSV or Excel workbook of customers or products: validate it first (nothing is
 * written), then import it. Every run is kept in the history below.
 */
function DataImport() {
  const toast = useToast();
  const [resource, setResource] = useState<ImportResource>("customers");
  const [file, setFile] = useState<{ name: string; content: string; type: ImportFileType } | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [offset, setOffset] = useState(0);
  const { pending, acquire, release } = useSubmitLock();

  const historyLoader = useCallback((signal: AbortSignal) => importsApi.list(PAGE_SIZE, offset, signal), [offset]);
  const history = useApiData(historyLoader);

  const reset = () => {
    setResult(null);
    setError(null);
  };

  const chooseFile = async (event: ChangeEvent<HTMLInputElement>) => {
    reset();
    const chosen = event.target.files?.[0];
    if (!chosen) {
      setFile(null);
      return;
    }
    const name = chosen.name.toLowerCase();
    if (name.endsWith(".xls")) {
      setFile(null);
      setError("Older .xls files are not supported. Save the workbook as .xlsx or CSV.");
      return;
    }
    const type: ImportFileType = name.endsWith(".xlsx") ? "xlsx" : "csv";
    const content = type === "xlsx" ? toBase64(await chosen.arrayBuffer()) : await chosen.text();
    if (content.length > MAX_CHARS) {
      setFile(null);
      setError(
        type === "xlsx"
          ? "The workbook is too large (1.5 MB at most). Split it into smaller files."
          : "The file is too large (2 MB at most). Split it into smaller files.",
      );
      return;
    }
    setFile({ name: chosen.name, content, type });
  };

  const run = async (dryRun: boolean, skipInvalid = false) => {
    if (!file || !acquire()) return;
    setError(null);
    try {
      const outcome = await importsApi.run(resource, {
        file_name: file.name,
        content: file.content,
        file_type: file.type,
        dry_run: dryRun,
        skip_invalid: skipInvalid,
      });
      setResult(outcome);
      if (outcome.status === "IMPORTED") toast.success(`Imported ${outcome.imported_rows} ${resource}.`);
      if (offset === 0) history.reload();
      else setOffset(0);
    } catch (caught) {
      setResult(null);
      setError(caught instanceof ApiError ? caught.message : "The file could not be processed.");
    } finally {
      release();
    }
  };

  const downloadTemplate = async () => {
    try {
      const template = await importsApi.template(resource);
      const url = URL.createObjectURL(new Blob([`${template.header}\n`], { type: "text/csv" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = `${resource}-template.csv`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The template could not be downloaded.");
    }
  };

  const validated = result?.status === "VALIDATED" && result.file_name === file?.name && result.resource_type === resource;
  const total = history.data?.total ?? 0;

  return (
    <div className="space-y-6">
      <ListToolbar title="Data import" subtitle="Load customers and products from CSV or Excel files" onRefresh={history.reload} refreshing={history.loading} />

      <section className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4" aria-label="Upload">
        <div className="flex flex-wrap items-end gap-4">
          <label className="text-sm font-medium text-slate-700">
            Records
            <select
              aria-label="Records to import"
              value={resource}
              onChange={(e) => {
                setResource(e.target.value as ImportResource);
                reset();
              }}
              className="mt-1 block rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
            >
              {(Object.keys(RESOURCE_LABELS) as ImportResource[]).map((value) => (
                <option key={value} value={value}>
                  {RESOURCE_LABELS[value]}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm font-medium text-slate-700">
            CSV or Excel file
            <input
              id="import-file"
              type="file"
              accept={`.csv,text/csv,.xlsx,${XLSX_TYPE}`}
              onChange={chooseFile}
              className="mt-1 block text-sm text-slate-600 file:mr-3 file:rounded-lg file:border file:border-slate-200 file:bg-white file:px-3 file:py-2 file:text-sm"
            />
          </label>
          <Button variant="secondary" type="button" onClick={downloadTemplate}>
            <Download size={16} />
            Template
          </Button>
        </div>
        <p className="text-xs text-slate-500">
          UTF-8 CSV or an Excel .xlsx workbook (first sheet) with a header row, up to 5,000 rows. {HINTS[resource]}
        </p>
        <FormError message={error} />
        <div className="flex flex-wrap gap-2">
          <Button type="button" onClick={() => run(true)} disabled={!file || pending}>
            {pending ? <Loader2 size={16} className="animate-spin" /> : <FileUp size={16} />}
            Validate
          </Button>
          {validated && result.rejected_rows === 0 && (
            <Button type="button" onClick={() => run(false)} disabled={pending}>
              Import {result.valid_rows} row{result.valid_rows === 1 ? "" : "s"}
            </Button>
          )}
          {validated && result.rejected_rows > 0 && result.valid_rows > 0 && (
            <Button type="button" variant="secondary" onClick={() => run(false, true)} disabled={pending}>
              Import {result.valid_rows} valid row{result.valid_rows === 1 ? "" : "s"}, skip {result.rejected_rows}
            </Button>
          )}
        </div>
      </section>

      {result && <ResultPanel result={result} />}

      <section className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden" aria-label="Import history">
        <h3 className="px-6 pt-5 text-sm font-semibold text-slate-900">History</h3>
        {history.loading && !history.data ? (
          <LoadingState label="Loading imports..." />
        ) : history.error && !history.data ? (
          <ErrorState error={history.error} onRetry={history.reload} />
        ) : !history.data || history.data.items.length === 0 ? (
          <EmptyState title="No imports yet" description="Validated and imported files appear here." />
        ) : (
          <div className="overflow-x-auto mt-3">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-3">When</th>
                  <th className="px-6 py-3">File</th>
                  <th className="px-6 py-3">Records</th>
                  <th className="px-6 py-3">Status</th>
                  <th className="px-6 py-3 text-right">Rows</th>
                  <th className="px-6 py-3 text-right">Imported</th>
                  <th className="px-6 py-3 text-right">Rejected</th>
                  <th className="px-6 py-3">By</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {history.data.items.map((item) => (
                  <tr key={item.id} data-testid="import-row">
                    <td className="px-6 py-3 text-slate-600 whitespace-nowrap">{formatDateTime(item.created_at)}</td>
                    <td className="px-6 py-3 text-slate-800">{item.file_name}</td>
                    <td className="px-6 py-3 text-slate-700">{RESOURCE_LABELS[item.resource_type]}</td>
                    <td className="px-6 py-3">
                      <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${STATUS_STYLES[item.status]}`}>{STATUS_LABELS[item.status]}</span>
                    </td>
                    <td className="px-6 py-3 text-right text-slate-700">{item.total_rows}</td>
                    <td className="px-6 py-3 text-right text-slate-700">{item.imported_rows}</td>
                    <td className="px-6 py-3 text-right text-slate-700">{item.rejected_rows}</td>
                    <td className="px-6 py-3 text-slate-600">{item.created_by_email ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {history.data && (
        <Pager
          label="Imports"
          offset={history.data.offset}
          limit={PAGE_SIZE}
          total={total}
          busy={history.loading || history.data.offset !== offset}
          onChange={setOffset}
        />
      )}
    </div>
  );
}

export default function DataImportPage() {
  return (
    <SessionGate>
      <DataImport />
    </SessionGate>
  );
}
