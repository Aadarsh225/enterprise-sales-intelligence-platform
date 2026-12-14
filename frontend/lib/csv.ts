/** One cell of a report: shown in the table and written to CSV as is. */
export type Cell = string | number | null;

export interface ReportColumn {
  key: string;
  label: string;
  align?: "right";
}

/**
 * A spreadsheet treats a cell starting with = + - @ (or a tab or carriage
 * return) as a formula. Text from the database such as a product name could do
 * that, so such text cells are prefixed with an apostrophe. Numbers are written
 * unchanged.
 */
function safeText(value: string): string {
  return /^[=+\-@\t\r]/.test(value) ? `'${value}` : value;
}

function csvCell(value: Cell): string {
  if (value === null) return "";
  const text = typeof value === "number" ? String(value) : safeText(value);
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

/** RFC 4180 CSV with a header row and CRLF line endings. */
export function toCsv(columns: ReportColumn[], rows: Record<string, Cell>[]): string {
  const lines = [columns.map((c) => csvCell(c.label)).join(",")];
  for (const row of rows) lines.push(columns.map((c) => csvCell(row[c.key] ?? null)).join(","));
  return `${lines.join("\r\n")}\r\n`;
}

/** Offer a CSV file to the user. A byte-order mark lets Excel read UTF-8 correctly. */
export function downloadCsv(fileName: string, csv: string): void {
  const blob = new Blob(["﻿", csv], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}
