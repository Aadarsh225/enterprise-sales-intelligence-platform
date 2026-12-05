
"use client";

import { Search, Bell } from "lucide-react";

export default function Header() {
  return (
    <header className="h-[86px] bg-white border-b border-slate-200 px-8 flex items-center justify-between">
      <div>
        <h2 className="text-xl font-bold text-slate-900">
          Dashboard
        </h2>
        <p className="text-sm text-slate-500">
          Welcome back to NexaSales
        </p>
      </div>

      <div className="flex items-center gap-6">
        <div className="flex items-center gap-3 bg-slate-100 rounded-lg px-4 py-2.5">
          <Search size={18} className="text-slate-400" />
          <input
            type="text"
            placeholder="Search..."
            className="bg-transparent outline-none text-sm w-32"
          />
        </div>

        <button className="text-slate-500 hover:text-blue-600">
          <Bell size={21} />
        </button>

        <div className="w-10 h-10 rounded-full bg-blue-100 text-blue-600 flex items-center justify-center font-semibold">
          A
        </div>
      </div>
    </header>
  );
}
