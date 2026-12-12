"use client";

import { Info } from "lucide-react";

import SessionGate from "@/components/auth/SessionGate";
import AnomaliesPanel from "@/components/insights/AnomaliesPanel";
import ChurnPanel from "@/components/insights/ChurnPanel";
import ForecastPanel from "@/components/insights/ForecastPanel";

function Insights() {
  return (
    <div className="space-y-6">
      <section>
        <h2 className="text-2xl font-bold text-slate-900">Insights</h2>
        <p className="text-sm text-slate-500 mt-1">Forecasts, churn risk and unusual activity, estimated from recorded orders</p>
      </section>

      <div className="flex items-start gap-3 rounded-lg border border-blue-100 bg-blue-50 px-4 py-3 text-sm text-blue-800">
        <Info size={18} className="mt-0.5 shrink-0" />
        <p>
          These are statistical estimates, not facts: forecasts carry a range, and a risk score is a prompt to look closer. Each model
          needs enough order history and says so when there is not enough yet.
        </p>
      </div>

      <ForecastPanel />
      <ChurnPanel />
      <AnomaliesPanel />
    </div>
  );
}

export default function InsightsPage() {
  return (
    <SessionGate>
      <Insights />
    </SessionGate>
  );
}
