"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Activity, Inbox, SlidersHorizontal } from "lucide-react";

const NAV_ITEMS = [
  { href: "/", label: "Queue", icon: Inbox },
  { href: "/monitoring", label: "Monitoring", icon: Activity },
  { href: "/brands", label: "Brand Policies", icon: SlidersHorizontal },
];

const API_BASE = (
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000"
).replace(/\/$/, "");

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [apiState, setApiState] = useState<"checking" | "ok" | "offline">("checking");

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/health`, { cache: "no-store" })
      .then((r) => (active ? setApiState(r.ok ? "ok" : "offline") : undefined))
      .catch(() => (active ? setApiState("offline") : undefined));
    return () => {
      active = false;
    };
  }, [pathname]);

  return (
    <div className="min-h-screen flex bg-[#FAFAFA]">
      <aside className="hidden md:flex md:w-[220px] md:shrink-0 md:flex-col border-r border-zinc-200/80 bg-white sticky top-0 h-screen">
        <div className="h-14 px-4 flex items-center gap-2.5 border-b border-zinc-200/70">
          <div className="h-6 w-6 rounded-[6px] bg-zinc-900 text-white flex items-center justify-center text-[12px] font-semibold tracking-tight select-none">
            D
          </div>
          <div className="min-w-0">
            <div className="text-[13px] font-semibold tracking-tight text-zinc-900 leading-none truncate">
              Dellivery Rescue
            </div>
            <div className="text-[10.5px] text-zinc-500 mt-1 leading-none">
              NDR Operations
            </div>
          </div>
        </div>

        <nav className="p-2.5 flex-1 space-y-0.5">
          {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
            const active =
              href === "/"
                ? pathname === "/" || pathname.startsWith("/shipments")
                : pathname.startsWith(href);
            return (
              <Link
                key={href}
                href={href}
                className={`group flex items-center gap-2.5 px-2.5 py-[7px] rounded-md text-[13px] font-medium transition-colors duration-150 ${
                  active
                    ? "bg-zinc-100 text-zinc-900"
                    : "text-zinc-600 hover:bg-zinc-50 hover:text-zinc-900"
                }`}
              >
                <Icon
                  className={`h-[15px] w-[15px] transition-colors ${
                    active ? "text-zinc-900" : "text-zinc-400 group-hover:text-zinc-600"
                  }`}
                  strokeWidth={1.75}
                />
                {label}
              </Link>
            );
          })}
        </nav>

        <div className="p-3 border-t border-zinc-200/70 flex items-center justify-between text-[11px] text-zinc-500">
          <span className="inline-flex items-center gap-1.5">
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                apiState === "ok"
                  ? "bg-emerald-500"
                  : apiState === "offline"
                  ? "bg-zinc-300"
                  : "bg-amber-400 animate-pulse"
              }`}
            />
            {apiState === "ok"
              ? "API connected"
              : apiState === "offline"
              ? "API offline"
              : "Connecting"}
          </span>
          <span className="font-mono text-[10px] text-zinc-400">v1.0</span>
        </div>
      </aside>

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="md:hidden h-12 px-4 bg-white/90 backdrop-blur border-b border-zinc-200/80 sticky top-0 z-20 flex items-center justify-between">
          <Link href="/" className="flex items-center gap-2 text-[13px] font-semibold text-zinc-900">
            <span className="h-5 w-5 rounded bg-zinc-900 text-white inline-flex items-center justify-center text-[11px]">
              D
            </span>
            Dellivery Rescue
          </Link>
          <nav className="flex items-center gap-3 text-[12px] font-medium text-zinc-600">
            <Link href="/" className={pathname === "/" ? "text-zinc-900" : ""}>
              Queue
            </Link>
            <Link href="/monitoring" className={pathname.startsWith("/monitoring") ? "text-zinc-900" : ""}>
              Monitor
            </Link>
            <Link href="/brands" className={pathname.startsWith("/brands") ? "text-zinc-900" : ""}>
              Brands
            </Link>
          </nav>
        </header>

        <main className="flex-1 w-full max-w-[1380px] mx-auto px-4 sm:px-6 md:px-8 py-6 md:py-7 animate-fade-rise">
          {children}
        </main>
      </div>
    </div>
  );
}
