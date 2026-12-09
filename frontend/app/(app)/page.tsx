
"use client";

import {
  DollarSign,
  ShoppingCart,
  Users,
  TrendingUp,
} from "lucide-react";

import Sidebar from "@/components/layout/Sidebar";
import Header from "@/components/layout/Header";
import StatCard from "@/components/dashboard/StatCard";
import RevenueChart from "@/components/dashboard/RevenueChart";
import RecentOrders from "@/components/dashboard/RecentOrders";

const stats = [
  {
    title: "Total Revenue",
    value: "$128,450",
    change: "+12.5%",
    trend: "up" as const,
    icon: DollarSign,
  },
  {
    title: "Total Orders",
    value: "1,845",
    change: "+8.2%",
    trend: "up" as const,
    icon: ShoppingCart,
  },
  {
    title: "Total Customers",
    value: "3,245",
    change: "+5.4%",
    trend: "up" as const,
    icon: Users,
  },
  {
    title: "Growth Rate",
    value: "18.6%",
    change: "+2.4%",
    trend: "up" as const,
    icon: TrendingUp,
  },
];

export default function DashboardPage() {
  return (
    <div className="min-h-screen w-full overflow-x-hidden bg-slate-50 flex">
      <Sidebar />

      <main className="flex-1 min-w-0">
        <Header />

        <div className="p-4 sm:p-6 lg:p-8 space-y-8">
          <section>
            <h2 className="text-2xl font-bold text-slate-900">
              Business Overview
            </h2>
            <p className="text-sm text-slate-500 mt-1">
              Monitor your business performance and sales activity.
            </p>
          </section>

          <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 sm:gap-6">
            {stats.map((stat) => (
              <StatCard key={stat.title} {...stat} />
            ))}
          </section>

          <section className="w-full min-w-0">
            <RevenueChart />
          </section>

          <section className="w-full min-w-0">
            <RecentOrders />
          </section>
        </div>
      </main>
    </div>
  );
}
