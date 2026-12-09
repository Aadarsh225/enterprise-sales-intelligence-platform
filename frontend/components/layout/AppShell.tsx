import type { ReactNode } from "react";

import NoRoleNotice from "@/components/auth/NoRoleNotice";

import Header from "./Header";
import Sidebar from "./Sidebar";

/** Sidebar and header around every signed-in page. Pages gate their own content with SessionGate. */
export default function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen w-full overflow-x-hidden bg-slate-50 flex">
      <Sidebar />

      <main className="flex-1 min-w-0 relative">
        <Header />

        <div className="p-4 sm:p-6 lg:p-8">
          <NoRoleNotice />
          {children}
        </div>
      </main>
    </div>
  );
}
