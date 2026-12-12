"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { useAuth } from "@/components/auth/AuthProvider";
import { isActive, preferenceNavigation, visibleTo, workspaceNavigation, type NavItem } from "./navigation";

function SidebarLink({ item, active }: { item: NavItem; active: boolean }) {
  const Icon = item.icon;
  return (
    <Link
      href={item.href}
      aria-current={active ? "page" : undefined}
      className={`flex items-center gap-3 px-3 py-3 rounded-lg ${
        active ? "bg-blue-600 text-white" : "text-slate-400 hover:bg-slate-800"
      }`}
    >
      <Icon size={19} />
      <span className="text-sm font-medium">{item.name}</span>
    </Link>
  );
}

export default function Sidebar() {
  const pathname = usePathname();
  const { user } = useAuth();

  return (
    <aside className="hidden md:flex md:w-[276px] shrink-0 min-h-screen bg-slate-950 text-white flex-col">
      <div className="px-6 py-7 border-b border-slate-800">
        <h1 className="text-2xl font-bold">
          Nexa<span className="text-blue-500">Sales</span>
        </h1>
        <p className="text-xs text-slate-400 mt-1">Enterprise Intelligence</p>
      </div>

      <nav className="flex-1 px-4 py-6" aria-label="Main navigation">
        <p className="text-xs font-semibold text-slate-500 mb-4 px-3">WORKSPACE</p>

        <div className="space-y-2">
          {visibleTo(workspaceNavigation, user?.roles).map((item) => (
            <SidebarLink key={item.href} item={item} active={isActive(pathname, item.href)} />
          ))}
        </div>

        <p className="text-xs font-semibold text-slate-500 mt-10 mb-4 px-3">PREFERENCES</p>

        <div className="space-y-2">
          {visibleTo(preferenceNavigation, user?.roles).map((item) => (
            <SidebarLink key={item.href} item={item} active={isActive(pathname, item.href)} />
          ))}
        </div>
      </nav>
    </aside>
  );
}
