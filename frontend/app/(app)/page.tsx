"use client";

import { DollarSign, RefreshCw, ShoppingCart, TrendingUp, Users } from "lucide-react";

import SessionGate from "@/components/auth/SessionGate";
import RecentOrders from "@/components/dashboard/RecentOrders";
import RevenueChart from "@/components/dashboard/RevenueChart";
import StatCard from "@/components/dashboard/StatCard";
import { customersApi } from "@/lib/api/customers";
import { ordersApi } from "@/lib/api/orders";
import { productsApi } from "@/lib/api/products";
import { formatCurrency, formatNumber } from "@/lib/format";
import { useApiData } from "@/lib/hooks/useApiData";

function Dashboard() {
  const orders = useApiData(ordersApi.list);
  const customers = useApiData(customersApi.list);
  const products = useApiData(productsApi.list);

  const loading = orders.loading || customers.loading || products.loading;
  const refresh = () => {
    orders.reload();
    customers.reload();
    products.reload();
  };

  const activeOrders = (orders.data ?? []).filter((o) => o.status !== "CANCELLED");
  const orderValue = activeOrders.reduce((sum, o) => sum + o.total_amount, 0);
  const unavailable = "Unavailable";

  return (
    <div className="space-y-8">
      <section className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">Business Overview</h2>
          <p className="text-sm text-slate-500 mt-1">Monitor your business performance and sales activity.</p>
        </div>
        <button
          onClick={refresh}
          disabled={loading}
          className="inline-flex items-center gap-2 self-start rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
        >
          <RefreshCw size={15} className={loading ? "animate-spin" : undefined} />
          Refresh
        </button>
      </section>

      <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 sm:gap-6">
        <StatCard
          title="Total Order Value"
          icon={DollarSign}
          loading={orders.loading && !orders.data}
          unavailable={!orders.data}
          value={orders.data ? formatCurrency(orderValue) : unavailable}
          caption={orders.data ? `Across ${formatNumber(activeOrders.length)} non-cancelled orders` : orders.error?.message}
        />
        <StatCard
          title="Total Orders"
          icon={ShoppingCart}
          loading={orders.loading && !orders.data}
          unavailable={!orders.data}
          value={orders.data ? formatNumber(orders.data.length) : unavailable}
          caption={orders.data ? "All orders in the system" : orders.error?.message}
        />
        <StatCard
          title="Total Customers"
          icon={Users}
          loading={customers.loading && !customers.data}
          unavailable={!customers.data}
          value={customers.data ? formatNumber(customers.data.length) : unavailable}
          caption={
            customers.data
              ? `${formatNumber(customers.data.filter((c) => c.is_active).length)} active`
              : customers.error?.message
          }
        />
        <StatCard
          title="Growth Rate"
          icon={TrendingUp}
          unavailable
          value="Not available"
          caption="Requires a period analytics endpoint (not yet built)"
        />
      </section>

      <section className="w-full min-w-0">
        <RevenueChart orders={orders.data} loading={orders.loading} error={orders.error} onRetry={orders.reload} />
      </section>

      <section className="w-full min-w-0">
        <RecentOrders
          orders={orders.data}
          customers={customers.data}
          products={products.data}
          loading={orders.loading}
          lookupsLoading={customers.loading || products.loading}
          error={orders.error}
          onRetry={orders.reload}
        />
      </section>
    </div>
  );
}

export default function DashboardPage() {
  return (
    <SessionGate>
      <Dashboard />
    </SessionGate>
  );
}
