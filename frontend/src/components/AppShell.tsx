"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BarChart3,
  LayoutGrid,
  Package,
  PanelLeftClose,
  PanelLeftOpen,
  RefreshCw,
  Settings,
  TriangleAlert,
} from "lucide-react";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutGrid },
  { href: "/monitoring", label: "Activity", icon: Activity },
  { href: "/ndr", label: "NDR Management", icon: TriangleAlert },
  { href: "/shipments", label: "Shipments", icon: Package },
  { href: "/analytics", label: "Analytics", icon: BarChart3 },
  { href: "/brands", label: "Settings", icon: Settings },
];

const API_BASE = (
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000"
).replace(/\/$/, "");

export function AppShell({
  title,
  topAction,
  children,
}: {
  title: string;
  topAction?: React.ReactNode;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const [apiOk, setApiOk] = useState<boolean | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [expanded, setExpanded] = useState(false);

  useEffect(() => {
    try {
      if (window.localStorage.getItem("dellivery_sidebar_expanded") === "1") {
        setExpanded(true);
      }
    } catch {
      // Ignore storage restrictions
    }
  }, []);

  const toggleSidebar = () => {
    setExpanded((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem("dellivery_sidebar_expanded", next ? "1" : "0");
      } catch {
        // Ignore storage restrictions
      }
      return next;
    });
  };

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/health`, { cache: "no-store" })
      .then((r) => (active ? setApiOk(r.ok) : undefined))
      .catch(() => (active ? setApiOk(false) : undefined));
    return () => {
      active = false;
    };
  }, [pathname]);

  const isActive = (href: string) => {
    if (href === "/") return pathname === "/";
    if (href === "/shipments") return pathname.startsWith("/shipments");
    return pathname.startsWith(href);
  };

  return (
    <div className="min-h-screen flex bg-canvas text-ink">
      {/* Expandable left navigation sidebar */}
      <aside
        className={`hidden md:flex shrink-0 flex-col py-3 bg-surface border-r border-line sticky top-0 h-screen z-30 transition-[width] duration-200 ease-[cubic-bezier(0.22,1,0.36,1)] ${
          expanded ? "w-[220px] px-3" : "w-[64px] items-center"
        }`}
      >
        <Link
          href="/"
          aria-label="Dellivery Rescue OS"
          className={`press h-10 rounded-[10px] flex items-center mb-4 overflow-hidden ${
            expanded ? "px-1.5 w-full" : "w-10 justify-center"
          }`}
        >
          {expanded ? (
            <img
              src="/logo-full.png"
              alt="Dellivery Rescue OS"
              className="h-8 w-auto max-w-[168px] object-contain"
            />
          ) : (
            <img
              src="/logo-mark.png"
              alt="Dellivery"
              width={32}
              height={32}
              className="h-8 w-8 shrink-0 object-contain"
            />
          )}
        </Link>

        <nav
          className={`flex-1 flex flex-col gap-1 ${expanded ? "w-full" : "items-center"}`}
          aria-label="Primary"
        >
          {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
            const active = isActive(href);
            return (
              <Link
                key={href}
                href={href}
                title={expanded ? undefined : label}
                aria-label={label}
                aria-current={active ? "page" : undefined}
                className={`press h-10 rounded-[10px] flex items-center whitespace-nowrap overflow-hidden ${
                  expanded ? "px-2.5 gap-2.5 w-full" : "w-10 justify-center"
                } ${
                  active
                    ? "bg-accent-soft text-accent"
                    : "text-subtle hover:bg-canvas hover:text-ink"
                }`}
              >
                <Icon className="h-[18px] w-[18px] shrink-0" strokeWidth={1.75} />
                {expanded && (
                  <span
                    className={`text-[13px] font-medium truncate ${
                      active ? "text-accent" : "text-ink"
                    }`}
                  >
                    {label}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>

        <div
          className={`flex flex-col gap-1 pt-2 border-t border-line ${
            expanded ? "w-full" : "items-center"
          }`}
        >
          <div
            aria-label={
              apiOk === true ? "API connected" : apiOk === false ? "API offline" : "Connecting"
            }
            title={apiOk === true ? "API connected" : apiOk === false ? "API offline" : "Connecting"}
            className={`h-9 flex items-center ${
              expanded ? "px-2.5 gap-2.5" : "w-10 justify-center"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full shrink-0 ${
                apiOk === true ? "bg-ok" : apiOk === false ? "bg-crit" : "bg-warn"
              }`}
            />
            {expanded && (
              <span className="text-[12px] text-muted whitespace-nowrap">
                {apiOk === true ? "Connected" : apiOk === false ? "Offline" : "Connecting"}
              </span>
            )}
          </div>

          <button
            type="button"
            onClick={toggleSidebar}
            title={expanded ? "Collapse sidebar" : "Expand sidebar"}
            aria-label={expanded ? "Collapse sidebar" : "Expand sidebar"}
            aria-expanded={expanded}
            className={`press h-10 rounded-[10px] flex items-center text-subtle hover:bg-canvas hover:text-ink ${
              expanded ? "px-2.5 gap-2.5 w-full" : "w-10 justify-center"
            }`}
          >
            {expanded ? (
              <>
                <PanelLeftClose className="h-[18px] w-[18px] shrink-0" strokeWidth={1.75} />
                <span className="text-[12.5px] font-medium whitespace-nowrap">Collapse</span>
              </>
            ) : (
              <PanelLeftOpen className="h-[18px] w-[18px] shrink-0" strokeWidth={1.75} />
            )}
          </button>
        </div>
      </aside>

      <div className="flex-1 min-w-0 flex flex-col">
        {/* Compact single-purpose top bar (no duplicate nav links) */}
        <header className="h-[52px] px-4 sm:px-6 md:px-8 bg-surface border-b border-line sticky top-0 z-20 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5 min-w-0">
            <Link
              href="/"
              aria-label="Home"
              className="md:hidden h-7 w-7 rounded-md inline-flex items-center justify-center shrink-0"
            >
              <img src="/logo-mark.png" alt="Dellivery" width={28} height={28} className="h-7 w-7 object-contain" />
            </Link>
            <span className="text-[14px] font-semibold tracking-[-0.015em] text-ink truncate">
              {title}
            </span>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            {topAction}
            <div className="relative">
              <button
                type="button"
                onClick={() => setMenuOpen((v) => !v)}
                aria-label="Account menu"
                aria-expanded={menuOpen}
                className="press h-8 w-8 rounded-full bg-accent-soft text-accent text-[11px] font-semibold inline-flex items-center justify-center"
              >
                RM
              </button>
              {menuOpen && (
                <>
                  <div
                    className="fixed inset-0 z-10"
                    onClick={() => setMenuOpen(false)}
                  />
                  <div className="absolute right-0 mt-1.5 w-44 panel py-1.5 z-20 animate-menu-in">
                    <div className="px-3 py-1.5 border-b border-line">
                      <div className="text-[12px] font-medium text-ink">NDR Desk</div>
                      <div className="text-[11px] text-muted">
                        {apiOk ? "Connected" : apiOk === false ? "Offline" : "Connecting"}
                      </div>
                    </div>
                    <Link
                      href="/brands"
                      onClick={() => setMenuOpen(false)}
                      className="block px-3 py-1.5 text-[12px] text-ink hover:bg-canvas"
                    >
                      Settings
                    </Link>
                    <Link
                      href="/monitoring"
                      onClick={() => setMenuOpen(false)}
                      className="block px-3 py-1.5 text-[12px] text-ink hover:bg-canvas"
                    >
                      Activity
                    </Link>
                  </div>
                </>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1 w-full max-w-[1320px] mx-auto px-4 sm:px-6 md:px-8 py-6 pb-20 md:pb-8">
          {children}
        </main>

        {/* Mobile bottom rail */}
        <nav
          aria-label="Mobile navigation"
          className="md:hidden fixed bottom-0 inset-x-0 h-14 bg-surface border-t border-line flex items-center justify-around z-20"
        >
          {NAV_ITEMS.slice(0, 5).map(({ href, label, icon: Icon }) => {
            const active = isActive(href);
            return (
              <Link
                key={href}
                href={href}
                aria-label={label}
                className={`h-10 w-10 rounded-[10px] inline-flex items-center justify-center ${
                  active ? "text-accent bg-accent-soft" : "text-subtle"
                }`}
              >
                <Icon className="h-[18px] w-[18px]" strokeWidth={1.75} />
              </Link>
            );
          })}
        </nav>
      </div>
    </div>
  );
}

export function SyncButton({
  polling,
  onClick,
}: {
  polling: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={polling}
      className="press inline-flex items-center gap-1.5 px-3 h-8 rounded-lg bg-accent text-white text-[12px] font-medium hover:bg-accent-hover disabled:opacity-60"
    >
      <RefreshCw className={`h-3.5 w-3.5 ${polling ? "animate-spin" : ""}`} />
      <span>{polling ? "Syncing" : "Sync TMS"}</span>
    </button>
  );
}
