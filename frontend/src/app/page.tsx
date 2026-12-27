"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowUpRight,
  MessageSquare,
  RefreshCw,
  Search,
  X,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { LangBadge, StatusBadge } from "@/components/StatusBadge";
import { api, OpsMetrics, ShipmentRow } from "@/lib/api";

const REASONS = [
  "",
  "CUSTOMER_NOT_REACHABLE",
  "ADDRESS_ISSUE",
  "FUTURE_DELIVERY_REQUESTED",
  "CUSTOMER_REFUSED",
  "COD_NOT_READY",
];

const STATUSES = [
  "",
  "OPEN",
  "CONTACTED",
  "IN_PROGRESS",
  "AWAITING_CONFIRMATION",
  "RESOLVED",
  "RTO_CONFIRMED",
  "HUMAN_TAKEOVER",
  "ESCALATED_OPS",
  "OPTED_OUT",
  "CLOSED_ABUSE",
];

const LANGS = ["", "en", "hi", "hinglish", "ta"];

const SEGMENT_COLORS: Record<string, string> = {
  CUSTOMER_NOT_REACHABLE: "bg-zinc-800",
  ADDRESS_ISSUE: "bg-sky-500",
  FUTURE_DELIVERY_REQUESTED: "bg-zinc-500",
  CUSTOMER_REFUSED: "bg-rose-500",
  COD_NOT_READY: "bg-amber-500",
  NEW_DELIVERY_SLOT: "bg-emerald-500",
  ADDRESS_CORRECTED: "bg-emerald-600",
  SWITCH_TO_PREPAID: "bg-teal-500",
  RTO_CONFIRMED: "bg-rose-500",
  OPT_OUT: "bg-zinc-400",
  CLOSED_ABUSE: "bg-rose-300",
  NO_RESPONSE: "bg-amber-400",
};

function humanizeCode(code: string): string {
  const s = code.replaceAll("_", " ").toLowerCase();
  return s.charAt(0).toUpperCase() + s.slice(1);
}

function MetricCell({
  label,
  value,
  meta,
  loading,
}: {
  label: string;
  value: React.ReactNode;
  meta?: React.ReactNode;
  loading?: boolean;
}) {
  return (
    <div className="px-4 py-3.5 transition-colors duration-150 hover:bg-zinc-50/70">
      <div className="text-[11.5px] font-medium text-zinc-500">{label}</div>
      {loading ? (
        <>
          <div className="skeleton h-7 w-16 mt-1.5" />
          <div className="skeleton h-3 w-28 mt-2" />
        </>
      ) : (
        <>
          <div className="text-[22px] font-semibold tracking-[-0.02em] text-zinc-900 mt-1 tabular-nums leading-tight">
            {value}
          </div>
          {meta && <div className="text-[11px] text-zinc-500 mt-1 truncate">{meta}</div>}
        </>
      )}
    </div>
  );
}

function SegmentedBar({
  title,
  counts,
}: {
  title: string;
  counts: Record<string, number>;
}) {
  const entries = Object.entries(counts)
    .filter(([, v]) => v > 0)
    .sort((a, b) => b[1] - a[1]);
  const total = entries.reduce((sum, [, v]) => sum + v, 0);
  if (total === 0) return null;

  return (
    <div className="bg-white border border-zinc-200/80 rounded-lg px-4 py-3 shadow-subtle">
      <div className="flex items-center justify-between mb-2">
        <span className="text-[11.5px] font-medium text-zinc-700">{title}</span>
        <span className="text-[11px] text-zinc-400 tabular-nums">{total} total</span>
      </div>
      <div className="flex h-2 w-full overflow-hidden rounded-full bg-zinc-100 gap-[2px]">
        {entries.map(([key, val]) => (
          <div
            key={key}
            title={`${humanizeCode(key)}: ${val} (${Math.round((val / total) * 100)}%)`}
            style={{ width: `${(val / total) * 100}%` }}
            className={`h-full first:rounded-l-full last:rounded-r-full transition-all duration-500 ease-out ${
              SEGMENT_COLORS[key] || "bg-zinc-400"
            }`}
          />
        ))}
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1 mt-2.5 text-[11px] text-zinc-600">
        {entries.slice(0, 5).map(([key, val]) => (
          <span key={key} className="inline-flex items-center gap-1.5 tabular-nums">
            <span
              className={`h-2 w-2 rounded-full ${
                SEGMENT_COLORS[key] || "bg-zinc-400"
              }`}
            />
            <span className="text-zinc-500">{humanizeCode(key)}</span>
            <span className="font-medium text-zinc-800">{val}</span>
          </span>
        ))}
      </div>
    </div>
  );
}

export default function OpsDashboardPage() {
  const [metrics, setMetrics] = useState<OpsMetrics | null>(null);
  const [rows, setRows] = useState<ShipmentRow[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [polling, setPolling] = useState(false);
  const [notice, setNotice] = useState<{ kind: "info" | "error"; text: string } | null>(
    null
  );

  const [q, setQ] = useState("");
  const [reason, setReason] = useState("");
  const [status, setStatus] = useState("");
  const [language, setLanguage] = useState("");
  const searchRef = useRef<HTMLInputElement>(null);

  const hasFilters = Boolean(q || reason || status || language);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "/" && document.activeElement?.tagName !== "INPUT") {
        e.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [m, list] = await Promise.all([
        api.getMetrics(),
        api.listShipments({
          q,
          reason_code: reason,
          status,
          language,
          per_page: "50",
        }),
      ]);
      setMetrics(m);
      setRows(list.items);
      setTotal(list.total);
      setNotice((prev) => (prev?.kind === "error" ? null : prev));
    } catch (err) {
      setNotice({
        kind: "error",
        text: err instanceof Error ? err.message : "Failed to load ops data",
      });
    } finally {
      setLoading(false);
    }
  }, [q, reason, status, language]);

  useEffect(() => {
    const timer = setTimeout(loadData, q ? 160 : 0);
    return () => clearTimeout(timer);
  }, [loadData, q]);

  const handlePoll = async () => {
    setPolling(true);
    setNotice(null);
    try {
      const res = await api.pollTms();
      setNotice({
        kind: res.status === "OK" ? "info" : "error",
        text:
          res.status === "OK"
            ? `Synced ${res.ingested} new NDR(s), started ${res.conversations_started || 0} chat(s).`
            : `Poll failed: ${res.error}`,
      });
      await loadData();
    } catch (err) {
      setNotice({
        kind: "error",
        text: err instanceof Error ? err.message : "TMS sync failed",
      });
    } finally {
      setPolling(false);
    }
  };

  const clearFilters = () => {
    setQ("");
    setReason("");
    setStatus("");
    setLanguage("");
  };

  const showInitialSkeleton = loading && !metrics;

  return (
    <AppShell>
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-3 mb-6">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-[20px] font-semibold tracking-[-0.02em] text-zinc-900">
              NDR Queue
            </h1>
            {metrics && (
              <span className="px-2 py-0.5 rounded-full bg-zinc-100 text-zinc-600 text-[11px] font-medium tabular-nums">
                {metrics.pending} open
              </span>
            )}
          </div>
          <p className="text-[13px] text-zinc-500 mt-0.5">
            Live COD failure recovery, customer conversations, and TMS write-back status.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={loadData}
            disabled={loading}
            className="btn-press inline-flex items-center gap-1.5 px-3 py-[7px] rounded-md bg-white border border-zinc-200/90 text-zinc-700 text-[12.5px] font-medium hover:bg-zinc-50 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
          <button
            onClick={handlePoll}
            disabled={polling}
            className="btn-press inline-flex items-center gap-1.5 px-3.5 py-[7px] rounded-md bg-zinc-900 text-white text-[12.5px] font-medium hover:bg-zinc-800 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${polling ? "animate-spin" : ""}`} />
            {polling ? "Syncing…" : "Sync TMS"}
          </button>
        </div>
      </div>

      {notice && (
        <div
          className={`mb-5 px-3.5 py-2.5 rounded-lg text-[12.5px] flex items-center justify-between gap-2 border animate-fade-rise ${
            notice.kind === "error"
              ? "bg-rose-50 border-rose-200/80 text-rose-800"
              : "bg-sky-50 border-sky-200/80 text-sky-800"
          }`}
        >
          <span className="inline-flex items-center gap-2">
            {notice.kind === "error" && <AlertCircle className="h-4 w-4 shrink-0" />}
            {notice.text}
          </span>
          <button
            onClick={() => setNotice(null)}
            className="text-current/60 hover:text-current p-0.5"
            aria-label="Dismiss message"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Unified hairline metrics grid */}
      <div className="bg-white border border-zinc-200/80 rounded-lg shadow-subtle overflow-hidden mb-5">
        <div className="grid grid-cols-2 lg:grid-cols-4 divide-y lg:divide-y-0 divide-x divide-zinc-200/70">
          <MetricCell
            loading={showInitialSkeleton}
            label="Total NDRs"
            value={metrics?.total_ndrs ?? 0}
            meta={`${metrics?.pending ?? 0} pending action`}
          />
          <MetricCell
            loading={showInitialSkeleton}
            label="Contacted"
            value={metrics?.contacted ?? 0}
            meta={`${metrics?.resolved ?? 0} resolved`}
          />
          <MetricCell
            loading={showInitialSkeleton}
            label="Rescue rate"
            value={`${metrics?.rescue_pct ?? 0}%`}
            meta={`${metrics?.rescued ?? 0} of ${metrics?.contacted ?? 0} contacted`}
          />
          <MetricCell
            loading={showInitialSkeleton}
            label="RTO / Opt-out"
            value={`${metrics?.rto_confirmed ?? 0} / ${metrics?.opted_out ?? 0}`}
            meta={`${metrics?.human_takeover_active ?? 0} human takeover`}
          />
        </div>
        <div className="grid grid-cols-2 lg:grid-cols-4 border-t border-zinc-200/70 divide-y lg:divide-y-0 divide-x divide-zinc-200/70">
          <MetricCell
            loading={showInitialSkeleton}
            label="Median resolve time"
            value={
              metrics?.median_time_to_resolve_minutes != null
                ? `${metrics.median_time_to_resolve_minutes}m`
                : "—"
            }
            meta={
              metrics?.avg_time_to_resolve_minutes != null
                ? `Avg ${metrics.avg_time_to_resolve_minutes}m · target < 120m`
                : "Target < 120m"
            }
          />
          <MetricCell
            loading={showInitialSkeleton}
            label="Cost / rescued"
            value={
              metrics?.cost_per_rescued_inr != null
                ? `₹${metrics.cost_per_rescued_inr}`
                : "—"
            }
            meta={`Total ₹${metrics?.total_cost_inr ?? 0} · target ≤ ₹10`}
          />
          <MetricCell
            loading={showInitialSkeleton}
            label="TMS writes confirmed"
            value={metrics?.tms_ops.succeeded ?? 0}
            meta={`${metrics?.tms_ops.reconciled ?? 0} reconciled from timeout`}
          />
          <MetricCell
            loading={showInitialSkeleton}
            label="Write exceptions"
            value={(metrics?.tms_ops.ambiguous ?? 0) + (metrics?.tms_ops.failed ?? 0)}
            meta={
              <Link
                href="/monitoring"
                className="underline decoration-zinc-300 underline-offset-2 hover:text-zinc-900"
              >
                Open monitoring
              </Link>
            }
          />
        </div>
      </div>

      {/* Live distribution bars (hidden automatically when empty) */}
      {metrics && metrics.total_ndrs > 0 && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-5">
          <SegmentedBar title="Failure reasons" counts={metrics.by_reason} />
          <SegmentedBar title="Outcomes" counts={metrics.by_outcome} />
        </div>
      )}

      {/* Filter toolbar */}
      <div className="flex flex-wrap items-center gap-2 mb-3">
        <div className="relative flex-1 min-w-[220px] max-w-sm">
          <Search className="h-3.5 w-3.5 text-zinc-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            ref={searchRef}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search AWB, NDR ID, or brand…"
            className="w-full pl-8 pr-8 py-[7px] text-[12.5px] bg-white border border-zinc-200/90 rounded-md placeholder:text-zinc-400 focus:outline-none focus:border-zinc-400 focus:ring-2 focus:ring-zinc-900/5 transition-all"
          />
          {!q && (
            <kbd className="hidden sm:inline-flex items-center px-1.5 py-0.5 text-[10px] font-mono text-zinc-400 bg-zinc-50 border border-zinc-200 rounded absolute right-2 top-1/2 -translate-y-1/2 pointer-events-none">
              /
            </kbd>
          )}
        </div>

        <select
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          className="px-2.5 py-[7px] text-[12.5px] bg-white border border-zinc-200/90 rounded-md text-zinc-700 focus:outline-none focus:border-zinc-400 transition-colors cursor-pointer"
        >
          {REASONS.map((r) => (
            <option key={r} value={r}>
              {r ? humanizeCode(r) : "All reasons"}
            </option>
          ))}
        </select>

        <select
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          className="px-2.5 py-[7px] text-[12.5px] bg-white border border-zinc-200/90 rounded-md text-zinc-700 focus:outline-none focus:border-zinc-400 transition-colors cursor-pointer"
        >
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s ? humanizeCode(s) : "All statuses"}
            </option>
          ))}
        </select>

        <select
          value={language}
          onChange={(e) => setLanguage(e.target.value)}
          className="px-2.5 py-[7px] text-[12.5px] bg-white border border-zinc-200/90 rounded-md text-zinc-700 focus:outline-none focus:border-zinc-400 transition-colors cursor-pointer"
        >
          {LANGS.map((l) => (
            <option key={l} value={l}>
              {l ? l.toUpperCase() : "All languages"}
            </option>
          ))}
        </select>

        {hasFilters && (
          <button
            onClick={clearFilters}
            className="btn-press inline-flex items-center gap-1 px-2.5 py-[7px] text-[12px] text-zinc-600 hover:text-zinc-900"
          >
            <X className="h-3.5 w-3.5" />
            Clear
          </button>
        )}

        <span className="text-[11.5px] text-zinc-500 ml-auto tabular-nums">
          {total} {total === 1 ? "shipment" : "shipments"}
        </span>
      </div>

      {/* Shipments table */}
      <div className="bg-white border border-zinc-200/80 rounded-lg shadow-subtle overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-zinc-50/70 border-b border-zinc-200/80 text-[11px] font-medium text-zinc-500">
                <th className="px-4 py-2.5 whitespace-nowrap">Shipment</th>
                <th className="px-4 py-2.5 whitespace-nowrap">Reason</th>
                <th className="px-4 py-2.5 whitespace-nowrap">Lang</th>
                <th className="px-4 py-2.5 whitespace-nowrap text-right">COD</th>
                <th className="px-4 py-2.5 whitespace-nowrap">Phone</th>
                <th className="px-4 py-2.5 whitespace-nowrap">Status</th>
                <th className="px-4 py-2.5 whitespace-nowrap">Outcome</th>
                <th className="px-4 py-2.5 whitespace-nowrap">Owner</th>
                <th className="px-4 py-2.5 text-right whitespace-nowrap"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100 text-[12.5px]">
              {loading ? (
                Array.from({ length: 5 }).map((_, idx) => (
                  <tr key={idx}>
                    <td className="px-4 py-3.5"><div className="skeleton h-4 w-28" /><div className="skeleton h-3 w-16 mt-1.5" /></td>
                    <td className="px-4 py-3.5"><div className="skeleton h-4 w-32" /></td>
                    <td className="px-4 py-3.5"><div className="skeleton h-4 w-10" /></td>
                    <td className="px-4 py-3.5"><div className="skeleton h-4 w-12 ml-auto" /></td>
                    <td className="px-4 py-3.5"><div className="skeleton h-4 w-20" /></td>
                    <td className="px-4 py-3.5"><div className="skeleton h-5 w-20 rounded-full" /></td>
                    <td className="px-4 py-3.5"><div className="skeleton h-5 w-20 rounded-full" /></td>
                    <td className="px-4 py-3.5"><div className="skeleton h-5 w-14 rounded-full" /></td>
                    <td className="px-4 py-3.5"><div className="skeleton h-4 w-14 ml-auto" /></td>
                  </tr>
                ))
              ) : rows.length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-6 py-14 text-center">
                    <div className="text-[13.5px] font-medium text-zinc-900">
                      {hasFilters ? "No matching shipments" : "Queue is empty"}
                    </div>
                    <p className="text-[12.5px] text-zinc-500 mt-1 max-w-sm mx-auto">
                      {hasFilters
                        ? "Adjust or clear your active filters to see more NDR records."
                        : "Sync open NDRs from the TMS sandbox or start an evaluation conversation to populate the queue."}
                    </p>
                    <div className="mt-4">
                      {hasFilters ? (
                        <button
                          onClick={clearFilters}
                          className="btn-press px-3 py-1.5 rounded-md border border-zinc-200 text-[12px] font-medium text-zinc-700 hover:bg-zinc-50"
                        >
                          Clear filters
                        </button>
                      ) : (
                        <button
                          onClick={handlePoll}
                          disabled={polling}
                          className="btn-press px-3.5 py-1.5 rounded-md bg-zinc-900 text-white text-[12px] font-medium hover:bg-zinc-800 disabled:opacity-50"
                        >
                          Sync TMS NDRs
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ) : (
                rows.map((r) => (
                  <tr
                    key={r.id}
                    className="group transition-colors duration-100 hover:bg-zinc-50/80"
                  >
                    <td className="px-4 py-3">
                      <Link
                        href={`/shipments/${encodeURIComponent(r.awb)}`}
                        className="font-mono text-[12.5px] font-medium text-zinc-900 hover:underline underline-offset-2"
                      >
                        {r.awb}
                      </Link>
                      <div className="text-[11px] text-zinc-500 mt-0.5">{r.brand}</div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="text-zinc-800">{humanizeCode(r.reason_code)}</div>
                      <div className="text-[11px] text-zinc-400 truncate max-w-[190px] mt-0.5">
                        {r.courier_remark || `Attempt ${r.attempt_no}`}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <LangBadge value={r.language} />
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums text-zinc-800">
                      ₹{r.cod_amount}
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-zinc-500">
                      {r.customer_phone_masked}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge value={r.status} />
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge value={r.outcome} />
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge value={r.conversation_owner} />
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-3 text-[12px]">
                        {r.conversation_id && (
                          <Link
                            href={`/chat/${r.conversation_id}`}
                            className="inline-flex items-center gap-1 text-zinc-500 hover:text-zinc-900 transition-colors"
                          >
                            <MessageSquare className="h-3.5 w-3.5" />
                            Chat
                          </Link>
                        )}
                        <Link
                          href={`/shipments/${encodeURIComponent(r.awb)}`}
                          className="inline-flex items-center gap-0.5 font-medium text-zinc-700 group-hover:text-zinc-950 transition-colors"
                        >
                          Open
                          <ArrowUpRight className="h-3.5 w-3.5 transition-transform duration-150 group-hover:translate-x-[1px] group-hover:-translate-y-[1px]" />
                        </Link>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </AppShell>
  );
}
