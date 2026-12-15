"use client";

import { useCallback, useState } from "react";

import { formatUtcDay } from "@/components/analytics/period";
import Pager from "@/components/ui/Pager";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/States";
import { analyticsApi } from "@/lib/api/analytics";
import { formatCurrency, formatNumber } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";

const PAGE_SIZE = 25;
const K_CHOICES = [2, 3, 4, 5, 6, 7, 8];

/** How well the clusters separate, in words, from the mean silhouette score (-1 to 1). */
function separation(score: number): string {
  if (score >= 0.5) return "clearly separated";
  if (score >= 0.25) return "reasonably separated";
  return "overlapping; treat them as a rough guide";
}

/**
 * K-means clusters of customers on recency, frequency and spend (Day 32).
 * Unlike the fixed RFM segments above, the groups come from the data; the
 * backend picks the number of clusters unless the user chooses one.
 */
export default function ClustersPanel({ asOf }: { asOf: string }) {
  const [k, setK] = useState<number | undefined>(undefined);
  const [cluster, setCluster] = useState<number | undefined>(undefined);
  const [offset, setOffset] = useState(0);
  const selection = `${asOf}|${k ?? "auto"}`;
  const [shownFor, setShownFor] = useState(selection);

  // A new day or k makes new clusters: the chosen cluster and page no longer apply.
  if (shownFor !== selection) {
    setShownFor(selection);
    setCluster(undefined);
    setOffset(0);
  }

  const report = useApiData(
    useCallback(
      async (signal: AbortSignal) => ({ selection, report: await analyticsApi.clusters({ as_of: asOf, k }, signal) }),
      [asOf, k, selection],
    ),
  );
  const membersKey = `${selection}|${cluster ?? "all"}|${offset}`;
  const members = useApiData(
    useCallback(
      async (signal: AbortSignal) => ({
        key: membersKey,
        page: await analyticsApi.clusterCustomers({ as_of: asOf, k, cluster, limit: PAGE_SIZE, offset }, signal),
      }),
      [asOf, k, cluster, offset, membersKey],
    ),
  );

  const data = report.data?.selection === selection ? report.data.report : undefined;
  const page = members.data?.key === membersKey ? members.data.page : undefined;
  const chooseCluster = (next: number | undefined) => {
    setCluster(next);
    setOffset(0);
  };

  return (
    <section
      className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden"
      data-testid="clusters-panel"
      data-state={data ? "ready" : report.error ? "error" : "loading"}
    >
      <div className="px-6 py-4 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-slate-900">Clusters</h3>
          <p className="text-sm text-slate-500">
            {data && data.k
              ? `${formatNumber(data.customers)} customers in ${data.k} clusters as of ${formatUtcDay(data.as_of)} (${
                  data.k_selection === "auto" ? "number chosen automatically" : "number chosen by you"
                })`
              : "Customers grouped by k-means on recency, order count and spend"}
          </p>
        </div>
        <label className="flex items-center gap-2 text-sm text-slate-600">
          Clusters
          <select
            aria-label="Number of clusters"
            value={k ?? ""}
            onChange={(e) => setK(e.target.value ? Number(e.target.value) : undefined)}
            className="border border-slate-200 rounded-lg px-3 py-2 text-sm text-slate-600"
          >
            <option value="">Automatic</option>
            {K_CHOICES.map((choice) => (
              <option key={choice} value={choice}>
                {choice}
              </option>
            ))}
          </select>
        </label>
      </div>

      {!data ? (
        report.error && !report.loading ? (
          <ErrorState error={report.error} onRetry={report.reload} />
        ) : (
          <LoadingState label="Clustering customers..." />
        )
      ) : !data.k ? (
        <EmptyState title="Not enough customers to cluster" description={data.note ?? "Clusters appear once customers have placed orders."} />
      ) : (
        <>
          <p className="px-6 pt-4 text-sm text-slate-600" data-testid="clusters-quality">
            Silhouette score {data.silhouette?.toFixed(2)}: the clusters are {separation(data.silhouette ?? 0)}. Recency, order count (log) and
            spend (log) are standardised so each counts equally.
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-left" data-testid="clusters-table">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-3">Cluster</th>
                  <th className="px-6 py-3 text-right">Customers</th>
                  <th className="px-6 py-3 text-right">Spend</th>
                  <th className="px-6 py-3 text-right">Avg. days since order</th>
                  <th className="px-6 py-3 text-right">Avg. orders</th>
                  <th className="px-6 py-3 text-right">Avg. spend</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.clusters.map((c) => (
                  <tr key={c.cluster} className={cluster === c.cluster ? "bg-blue-50" : undefined}>
                    <td className="px-6 py-3 text-sm">
                      <button
                        type="button"
                        onClick={() => chooseCluster(cluster === c.cluster ? undefined : c.cluster)}
                        aria-pressed={cluster === c.cluster}
                        className="font-medium text-left text-slate-900 hover:text-blue-700"
                      >
                        Cluster {c.cluster}
                      </button>
                      <p className="text-xs text-slate-500">{c.profile}</p>
                    </td>
                    <td className="px-6 py-3 text-sm text-right text-slate-700">
                      {formatNumber(c.customers)}
                      <span className="block text-xs text-slate-500">{c.share_percent.toFixed(1)}%</span>
                    </td>
                    <td className="px-6 py-3 text-sm text-right text-slate-700">
                      {formatCurrency(c.monetary)}
                      <span className="block text-xs text-slate-500">{c.monetary_share_percent.toFixed(1)}%</span>
                    </td>
                    <td className="px-6 py-3 text-sm text-right text-slate-700">{formatNumber(c.average_recency_days)}</td>
                    <td className="px-6 py-3 text-sm text-right text-slate-700">{formatNumber(c.average_frequency)}</td>
                    <td className="px-6 py-3 text-sm text-right text-slate-900">{formatCurrency(c.average_monetary)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="px-6 py-4 border-t border-slate-100 flex items-center justify-between gap-3">
            <h4 className="text-sm font-semibold text-slate-900">{cluster ? `Customers in cluster ${cluster}` : "All clustered customers"}</h4>
            {cluster !== undefined && (
              <button type="button" onClick={() => chooseCluster(undefined)} className="text-sm text-blue-700 hover:text-blue-900">
                Show all
              </button>
            )}
          </div>
          {!page ? (
            members.error && !members.loading ? (
              <ErrorState error={members.error} onRetry={members.reload} />
            ) : (
              <LoadingState label="Loading customers..." />
            )
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-left" data-testid="cluster-members-table">
                  <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                    <tr>
                      <th className="px-6 py-3">Customer</th>
                      <th className="px-6 py-3 text-right">Cluster</th>
                      <th className="px-6 py-3">RFM segment</th>
                      <th className="px-6 py-3 text-right">Last order</th>
                      <th className="px-6 py-3 text-right">Orders</th>
                      <th className="px-6 py-3 text-right">Spend</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {page.items.map((c) => (
                      <tr key={c.customer_id}>
                        <td className="px-6 py-3 text-sm font-medium text-slate-800">{`${c.name} (${c.customer_code})`}</td>
                        <td className="px-6 py-3 text-sm text-right text-slate-700">{c.cluster}</td>
                        <td className="px-6 py-3 text-sm text-slate-700">{c.segment}</td>
                        <td className="px-6 py-3 text-sm text-right text-slate-700">{formatUtcDay(c.last_order_date)}</td>
                        <td className="px-6 py-3 text-sm text-right text-slate-700">{formatNumber(c.frequency)}</td>
                        <td className="px-6 py-3 text-sm text-right text-slate-900">{formatCurrency(c.monetary)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="px-6 py-4 border-t border-slate-100">
                <Pager offset={page.offset} limit={PAGE_SIZE} total={page.total} busy={members.loading} label="Clustered customers" onChange={setOffset} />
              </div>
            </>
          )}
        </>
      )}
    </section>
  );
}
