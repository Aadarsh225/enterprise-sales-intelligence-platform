"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Bell, LogOut, Menu, Search, X } from "lucide-react";

import { useAuth } from "@/components/auth/AuthProvider";
import { currentNavItem, isActive, preferenceNavigation, workspaceNavigation } from "./navigation";

function displayName(user: { first_name?: string; last_name?: string; email: string }): string {
  const name = [user.first_name, user.last_name].filter(Boolean).join(" ");
  return name || user.email;
}

export default function Header() {
  const pathname = usePathname();
  const { user, logout } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const accountRef = useRef<HTMLDivElement>(null);
  const page = currentNavItem(pathname);

  useEffect(() => {
    if (!accountOpen) return;
    const close = (event: MouseEvent) => {
      if (accountRef.current && !accountRef.current.contains(event.target as Node)) setAccountOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [accountOpen]);

  const handleLogout = async () => {
    setSigningOut(true);
    await logout();
  };

  const initial = (user?.first_name ?? user?.email ?? "?").charAt(0).toUpperCase();

  return (
    <>
      <header className="h-[86px] bg-white border-b border-slate-200 px-4 sm:px-8 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <button
            onClick={() => setMenuOpen(!menuOpen)}
            className="md:hidden text-slate-700"
            aria-label="Toggle navigation menu"
            aria-expanded={menuOpen}
          >
            {menuOpen ? <X size={24} /> : <Menu size={24} />}
          </button>

          <div>
            <h2 className="text-xl font-bold text-slate-900">{page.name}</h2>
            <p className="text-sm text-slate-500">{page.description}</p>
          </div>
        </div>

        <div className="flex items-center gap-3 sm:gap-6">
          <div className="hidden sm:flex items-center gap-3 bg-slate-100 rounded-lg px-4 py-2.5">
            <Search size={18} className="text-slate-400" />
            <input type="text" placeholder="Search..." aria-label="Search" className="bg-transparent outline-none text-sm w-32" />
          </div>

          <button aria-label="Notifications" className="text-slate-500 hover:text-blue-600">
            <Bell size={21} />
          </button>

          <div className="relative" ref={accountRef}>
            <button
              onClick={() => setAccountOpen(!accountOpen)}
              aria-label="Account menu"
              aria-expanded={accountOpen}
              className="w-10 h-10 rounded-full bg-blue-100 text-blue-600 flex items-center justify-center font-semibold"
            >
              {initial}
            </button>

            {accountOpen && user && (
              <div className="absolute right-0 mt-2 w-64 bg-white border border-slate-200 rounded-xl shadow-lg z-50 p-4">
                <p className="text-sm font-semibold text-slate-900 truncate">{displayName(user)}</p>
                <p className="text-xs text-slate-500 truncate">{user.email}</p>
                {user.roles && (
                  <p className="text-xs text-slate-500 mt-2">
                    Role: <span className="font-medium text-slate-700">{user.roles.join(", ") || "No role assigned"}</span>
                  </p>
                )}
                <button
                  onClick={handleLogout}
                  disabled={signingOut}
                  className="mt-4 w-full flex items-center justify-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
                >
                  <LogOut size={16} />
                  {signingOut ? "Signing out..." : "Sign out"}
                </button>
              </div>
            )}
          </div>
        </div>
      </header>

      {menuOpen && (
        <div className="md:hidden absolute top-[86px] left-0 right-0 z-50 bg-slate-950 text-white shadow-xl p-4">
          <nav className="space-y-2" aria-label="Mobile navigation">
            {workspaceNavigation.map((item) => {
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={() => setMenuOpen(false)}
                  className={`flex items-center gap-3 p-3 rounded-lg ${
                    isActive(pathname, item.href) ? "bg-blue-600 text-white" : "text-slate-300 hover:bg-slate-800"
                  }`}
                >
                  <Icon size={19} />
                  <span className="text-sm font-medium">{item.name}</span>
                </Link>
              );
            })}

            <div className="border-t border-slate-800 pt-3">
              {preferenceNavigation.map((item) => {
                const Icon = item.icon;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={() => setMenuOpen(false)}
                    className="flex items-center gap-3 p-3 text-slate-300"
                  >
                    <Icon size={19} />
                    {item.name}
                  </Link>
                );
              })}
            </div>
          </nav>
        </div>
      )}
    </>
  );
}
