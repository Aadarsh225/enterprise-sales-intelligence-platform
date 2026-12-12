import type { TrendGranularity } from "@/lib/api/types";

/** Analytics periods are whole UTC days, as the backend defines them. */
export interface Period {
  date_from: string;
  date_to: string;
}

export const PRESETS = [
  { id: "7", label: "7 days", days: 7 },
  { id: "30", label: "30 days", days: 30 },
  { id: "90", label: "90 days", days: 90 },
  { id: "365", label: "12 months", days: 365 },
] as const;

export type PresetId = (typeof PRESETS)[number]["id"];

export function todayUtc(): string {
  return new Date().toISOString().slice(0, 10);
}

export function shiftDays(iso: string, days: number): string {
  const date = new Date(`${iso}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

export function presetPeriod(days: number): Period {
  const end = todayUtc();
  return { date_from: shiftDays(end, -(days - 1)), date_to: end };
}

export function periodDays(period: Period): number {
  return Math.round((Date.parse(`${period.date_to}T00:00:00Z`) - Date.parse(`${period.date_from}T00:00:00Z`)) / 86_400_000) + 1;
}

/** A sensible default bucket size: days for up to two months, then weeks, then months. */
export function defaultGranularity(period: Period): TrendGranularity {
  const days = periodDays(period);
  if (days <= 62) return "day";
  if (days <= 366) return "week";
  return "month";
}

export function formatUtcDay(iso: string, options: Intl.DateTimeFormatOptions = { day: "numeric", month: "short", year: "numeric" }): string {
  return new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString("en-US", { timeZone: "UTC", ...options });
}

export function bucketLabel(iso: string, granularity: TrendGranularity, long = false): string {
  if (granularity === "month") return formatUtcDay(iso, { month: long ? "long" : "short", year: "numeric" });
  const day = formatUtcDay(iso, { day: "numeric", month: "short", ...(long ? { year: "numeric" } : {}) });
  return granularity === "week" && long ? `Week of ${day}` : day;
}

export function formatPeriod(period: Period): string {
  return `${formatUtcDay(period.date_from)} – ${formatUtcDay(period.date_to)}`;
}
