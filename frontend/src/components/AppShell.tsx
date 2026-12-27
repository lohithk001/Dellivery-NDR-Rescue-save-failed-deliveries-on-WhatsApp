"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Activity, LayoutDashboard, PackageCheck, SlidersHorizontal } from "lucide-react";

const NAV_ITEMS = [
  { href: "/", label: "Ops Queue", icon: LayoutDashboard },
  { href: "/monitoring", label: "Monitoring", icon: Activity },
  { href: "/brands", label: "Brand Policies", icon: SlidersHorizontal },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  return (
    <div className="min-h-screen flex bg-slate-50">
      <aside className="hidden md:flex md:w-56 md:flex-col border-r border-slate-200 bg-white">
        <div className="h-14 px-4 flex items-center gap-2 border-b border-slate-200">
          <div className="h-7 w-7 rounded-md bg-slate-900 text-white flex items-center justify-center">
            <PackageCheck className="h-4 w-4" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight text-slate-900 leading-none">
              Dellivery Rescue
            </div>
            <div className="text-[11px] text-slate-500 mt-0.5 leading-none">
              NDR Operations OS
            </div>
          </div>
        </div>
        <nav className="p-2.5 flex-1 space-y-1">
          {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
            const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
            return (
              <Link
                key={href}
                href={href}
                className={`flex items-center gap-2.5 px-3 py-2 rounded-md text-sm font-medium transition-colors ${
                  active
                    ? "bg-slate-900 text-white"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                <Icon className="h-4 w-4" />
                {label}
              </Link>
            );
          })}
        </nav>
        <div className="p-3 border-t border-slate-200 text-[11px] text-slate-500 leading-relaxed">
          PII masked in AI prompts & logs. Idempotent TMS write-back enabled.
        </div>
      </aside>
      <main className="flex-1 min-w-0">
        <header className="md:hidden h-12 px-4 bg-white border-b border-slate-200 flex items-center justify-between">
          <Link href="/" className="text-sm font-semibold text-slate-900">
            Dellivery Rescue OS
          </Link>
          <div className="flex items-center gap-3 text-xs text-slate-600">
            <Link href="/monitoring">Monitoring</Link>
            <Link href="/brands">Brands</Link>
          </div>
        </header>
        <div className="p-5 md:p-7 max-w-[1440px] mx-auto">{children}</div>
      </main>
    </div>
  );
}
