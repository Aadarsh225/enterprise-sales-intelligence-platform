
"use client";

import { useState } from "react";
import {
  Search,
  Bell,
  Menu,
  X,
  LayoutDashboard,
  Users,
  Package,
  ShoppingCart,
  ChartNoAxesCombined,
  Settings,
} from "lucide-react";

const navigation = [
  { name: "Dashboard", icon: LayoutDashboard, href: "/" },
  { name: "Customers", icon: Users, href: "/customers" },
  { name: "Products", icon: Package, href: "/products" },
  { name: "Orders", icon: ShoppingCart, href: "/orders" },
  { name: "Analytics", icon: ChartNoAxesCombined, href: "/analytics" },
];

export default function Header() {
  const [menuOpen, setMenuOpen] = useState(false);

  return (
    <>
      <header className="h-[86px] bg-white border-b border-slate-200 px-4 sm:px-8 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <button
            onClick={() => setMenuOpen(!menuOpen)}
            className="md:hidden text-slate-700"
            aria-label="Toggle navigation menu"
          >
            {menuOpen ? <X size={24} /> : <Menu size={24} />}
          </button>

          <div>
            <h2 className="text-xl font-bold text-slate-900">
              Dashboard
            </h2>
            <p className="text-sm text-slate-500">
              Welcome back to NexaSales
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3 sm:gap-6">
          <div className="hidden sm:flex items-center gap-3 bg-slate-100 rounded-lg px-4 py-2.5">
            <Search size={18} className="text-slate-400" />
            <input
              type="text"
              placeholder="Search..."
              className="bg-transparent outline-none text-sm w-32"
            />
          </div>

          <button
            aria-label="Notifications"
            className="text-slate-500 hover:text-blue-600"
          >
            <Bell size={21} />
          </button>

          <div className="w-10 h-10 rounded-full bg-blue-100 text-blue-600 flex items-center justify-center font-semibold">
            A
          </div>
        </div>
      </header>

      {menuOpen && (
        <div className="md:hidden absolute top-[86px] left-0 right-0 z-50 bg-slate-950 text-white shadow-xl p-4">
          <nav className="space-y-2">
            {navigation.map((item) => {
              const Icon = item.icon;

              return (
                <a
                  key={item.name}
                  href={item.href}
                  onClick={() => setMenuOpen(false)}
                  className="flex items-center gap-3 p-3 rounded-lg text-slate-300 hover:bg-slate-800"
                >
                  <Icon size={19} />
                  <span className="text-sm font-medium">
                    {item.name}
                  </span>
                </a>
              );
            })}

            <div className="border-t border-slate-800 pt-3">
              <a
                href="/settings"
                onClick={() => setMenuOpen(false)}
                className="flex items-center gap-3 p-3 text-slate-300"
              >
                <Settings size={19} />
                Settings
              </a>
            </div>
          </nav>
        </div>
      )}
    </>
  );
}
