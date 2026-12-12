"use client";

import { useState } from "react";

import { periodDays, PRESETS, presetPeriod, todayUtc, type Period, type PresetId } from "./period";

interface PeriodPickerProps {
  value: Period;
  preset: PresetId | "custom";
  onChange: (period: Period, preset: PresetId | "custom") => void;
}

const MAX_DAYS = 366 * 5;

/** Preset ranges plus a custom from/to range. Dates are UTC days. */
export default function PeriodPicker({ value, preset, onChange }: PeriodPickerProps) {
  const [draft, setDraft] = useState<Period>(value);
  const [editing, setEditing] = useState(false);
  const invalid =
    !draft.date_from || !draft.date_to || draft.date_from > draft.date_to ? "Choose a start date on or before the end date." :
    periodDays(draft) > MAX_DAYS ? "The period can be at most five years." : null;

  return (
    <div className="flex flex-col gap-3" data-testid="period-picker">
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Period">
        {PRESETS.map((p) => (
          <button
            key={p.id}
            type="button"
            aria-pressed={preset === p.id}
            onClick={() => {
              setEditing(false);
              onChange(presetPeriod(p.days), p.id);
            }}
            className={`px-3 py-1.5 rounded-lg text-sm font-medium border ${
              preset === p.id ? "bg-blue-600 border-blue-600 text-white" : "bg-white border-slate-200 text-slate-600 hover:bg-slate-50"
            }`}
          >
            {p.label}
          </button>
        ))}
        <button
          type="button"
          aria-pressed={preset === "custom"}
          aria-expanded={editing}
          onClick={() => {
            setDraft(value);
            setEditing((open) => !open);
          }}
          className={`px-3 py-1.5 rounded-lg text-sm font-medium border ${
            preset === "custom" ? "bg-blue-600 border-blue-600 text-white" : "bg-white border-slate-200 text-slate-600 hover:bg-slate-50"
          }`}
        >
          Custom
        </button>
      </div>

      {editing && (
        <form
          className="flex flex-wrap items-end gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (invalid) return;
            setEditing(false);
            onChange(draft, "custom");
          }}
        >
          <label className="text-sm text-slate-600 flex flex-col gap-1">
            From
            <input
              type="date"
              value={draft.date_from}
              max={todayUtc()}
              onChange={(e) => setDraft({ ...draft, date_from: e.target.value })}
              className="border border-slate-200 rounded-lg px-3 py-1.5 text-sm"
            />
          </label>
          <label className="text-sm text-slate-600 flex flex-col gap-1">
            To
            <input
              type="date"
              value={draft.date_to}
              onChange={(e) => setDraft({ ...draft, date_to: e.target.value })}
              className="border border-slate-200 rounded-lg px-3 py-1.5 text-sm"
            />
          </label>
          <button type="submit" disabled={!!invalid} className="px-4 py-1.5 rounded-lg bg-blue-600 text-white text-sm font-medium disabled:opacity-50">
            Apply
          </button>
          {invalid && <p className="text-sm text-red-600 w-full" role="alert">{invalid}</p>}
        </form>
      )}
    </div>
  );
}
