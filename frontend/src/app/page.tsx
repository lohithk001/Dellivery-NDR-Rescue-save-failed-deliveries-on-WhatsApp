"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { RefreshCw, Search, MessageSquare, ArrowUpRight, AlertCircle } from "lucide-react";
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

function KPICard({
  label,
  value,
  sub,
}: {
  label: string;
  value: string | number;
  sub?: React.ReactNode;
}) {
  return (
    <div className="bg-white border border-slate-200 rounded-lg px-4 py-3.5">
      <div className="text-xs font-medium text-slate-500">{label}</div>
      <div className="text-2xl font-semibold tracking-tight text-slate-900 mt-1 tabular-nums">
        {value}
      </div>
      {sub && <div className="text-[11px] text-slate-500 mt-1 truncate">{sub}</div>}
    </div>
  );
}

export default function OpsDashboardPage() {
  const [metrics, setMetrics] = useState<OpsMetrics | null>(null);
  const [rows, setRows] = useState<ShipmentRow[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [polling, setPolling] = useState(false);
  const [pollMsg, setPollMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [q, setQ] = useState("");
  const [reason, setReason] = useState("");
  const [status, setStatus] = useState("");
  const [language, setLanguage] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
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
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load ops data");
    } finally {
      setLoading(false);
    }
  }, [q, reason, status, language]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handlePoll = async () => {
    setPolling(true);
    setPollMsg(null);
    try {
      const res = await api.pollTms();
      setPollMsg(
        res.status === "OK"
          ? `Synced ${res.ingested} new NDR(s), started ${res.conversations_started || 0} chat(s).`
          : `Poll error: ${res.error}`
      );
      await loadData();
    } catch (err) {
      setPollMsg(err instanceof Error ? err.message : "TMS poll failed");
    } finally {
      setPolling(false);
    }
  };

  return (
    <AppShell>
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-6">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            NDR Operations Command Center
          </h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Live metrics computed from persisted shipments, conversations, and TMS writes.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={handlePoll}
            disabled={polling}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-slate-900 text-white text-xs font-medium hover:bg-slate-800 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${polling ? "animate-spin" : ""}`} />
            Sync TMS NDRs
          </button>
          <button
            onClick={loadData}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-white border border-slate-200 text-slate-700 text-xs font-medium hover:bg-slate-50"
          >
            Refresh
          </button>
        </div>
      </div>

      {pollMsg && (
        <div className="mb-4 px-3.5 py-2 rounded-md bg-sky-50 border border-sky-200 text-sky-800 text-xs">
          {pollMsg}
        </div>
      )}
      {error && (
        <div className="mb-4 px-3.5 py-2.5 rounded-md bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center gap-2">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Live KPI strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-5">
        <KPICard
          label="Total NDR Shipments"
          value={metrics?.total_ndrs ?? "—"}
          sub={`${metrics?.pending ?? 0} pending action`}
        />
        <KPICard
          label="Contacted"
          value={metrics?.contacted ?? "—"}
          sub={`${metrics?.resolved ?? 0} resolved`}
        />
        <KPICard
          label="Rescued %"
          value={metrics ? `${metrics.rescue_pct}%` : "—"}
          sub={`${metrics?.rescued ?? 0} rescued / ${metrics?.contacted ?? 0} contacted`}
        />
        <KPICard
          label="RTO / Opt-Out"
          value={metrics ? `${metrics.rto_confirmed} / ${metrics.opted_out}` : "—"}
          sub={`${metrics?.human_takeover_active ?? 0} human takeover active`}
        />
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-6">
        <KPICard
          label="Median Time to Resolve"
          value={
            metrics?.median_time_to_resolve_minutes != null
              ? `${metrics.median_time_to_resolve_minutes}m`
              : "—"
          }
          sub={
            metrics?.avg_time_to_resolve_minutes != null
              ? `Avg: ${metrics.avg_time_to_resolve_minutes}m`
              : "Target: < 120m"
          }
        />
        <KPICard
          label="Cost / Rescued"
          value={
            metrics?.cost_per_rescued_inr != null
              ? `₹${metrics.cost_per_rescued_inr}`
              : "—"
          }
          sub={`Total est: ₹${metrics?.total_cost_inr ?? 0} (Target ≤ ₹10)`}
        />
        <KPICard
          label="TMS Writes OK / Reconciled"
          value={
            metrics
              ? `${metrics.tms_ops.succeeded} / ${metrics.tms_ops.reconciled}`
              : "—"
          }
          sub="Idempotent outbox confirmed"
        />
        <KPICard
          label="TMS Ambiguous / Failed"
          value={
            metrics
              ? `${metrics.tms_ops.ambiguous} / ${metrics.tms_ops.failed}`
              : "—"
          }
          sub={
            <Link href="/monitoring" className="underline hover:text-slate-800">
              Inspect monitoring
            </Link>
          }
        />
      </div>

      {/* Filters */}
      <div className="bg-white border border-slate-200 rounded-lg mb-4 p-3 flex flex-wrap items-center gap-2.5">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="h-3.5 w-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search AWB, NDR ID, or brand..."
            className="w-full pl-8 pr-3 py-1.5 text-xs border border-slate-200 rounded-md focus:outline-none focus:ring-1 focus:ring-slate-400"
          />
        </div>
        <select
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          className="px-2.5 py-1.5 text-xs border border-slate-200 rounded-md bg-white text-slate-700"
        >
          {REASONS.map((r) => (
            <option key={r} value={r}>
              {r ? r.replaceAll("_", " ") : "All Reasons"}
            </option>
          ))}
        </select>
        <select
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          className="px-2.5 py-1.5 text-xs border border-slate-200 rounded-md bg-white text-slate-700"
        >
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s ? s.replaceAll("_", " ") : "All Statuses"}
            </option>
          ))}
        </select>
        <select
          value={language}
          onChange={(e) => setLanguage(e.target.value)}
          className="px-2.5 py-1.5 text-xs border border-slate-200 rounded-md bg-white text-slate-700"
        >
          {LANGS.map((l) => (
            <option key={l} value={l}>
              {l ? l.toUpperCase() : "All Languages"}
            </option>
          ))}
        </select>
        <span className="text-[11px] text-slate-500 ml-auto tabular-nums">
          {total} shipment(s)
        </span>
      </div>

      {/* Shipments Table */}
      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-medium text-slate-500 uppercase tracking-wider">
                <th className="px-4 py-2.5">AWB / Brand</th>
                <th className="px-4 py-2.5">Reason</th>
                <th className="px-4 py-2.5">Lang</th>
                <th className="px-4 py-2.5">COD</th>
                <th className="px-4 py-2.5">Phone</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5">Outcome</th>
                <th className="px-4 py-2.5">Owner</th>
                <th className="px-4 py-2.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {loading ? (
                <tr>
                  <td colSpan={9} className="px-4 py-8 text-center text-slate-400">
                    Loading live shipments...
                  </td>
                </tr>
              ) : rows.length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-4 py-8 text-center text-slate-500">
                    No shipments match the current filters. Trigger{" "}
                    <span className="font-medium">Sync TMS NDRs</span> or start an eval
                    conversation to populate live records.
                  </td>
                </tr>
              ) : (
                rows.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-2.5">
                      <Link
                        href={`/shipments/${encodeURIComponent(r.awb)}`}
                        className="font-mono font-medium text-slate-900 hover:underline"
                      >
                        {r.awb}
                      </Link>
                      <div className="text-[11px] text-slate-500">{r.brand}</div>
                    </td>
                    <td className="px-4 py-2.5">
                      <div className="text-slate-800">
                        {r.reason_code.replaceAll("_", " ")}
                      </div>
                      <div className="text-[11px] text-slate-400 truncate max-w-[180px]">
                        {r.courier_remark || `Attempt #${r.attempt_no}`}
                      </div>
                    </td>
                    <td className="px-4 py-2.5">
                      <LangBadge value={r.language} />
                    </td>
                    <td className="px-4 py-2.5 tabular-nums text-slate-800">
                      ₹{r.cod_amount}
                    </td>
                    <td className="px-4 py-2.5 font-mono text-[11px] text-slate-500">
                      {r.customer_phone_masked}
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusBadge value={r.status} />
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusBadge value={r.outcome} />
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusBadge value={r.conversation_owner} />
                    </td>
                    <td className="px-4 py-2.5 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-2">
                        {r.conversation_id && (
                          <Link
                            href={`/chat/${r.conversation_id}`}
                            className="inline-flex items-center gap-1 text-slate-600 hover:text-slate-900"
                            title="Open customer chat view"
                          >
                            <MessageSquare className="h-3.5 w-3.5" />
                            Chat
                          </Link>
                        )}
                        <Link
                          href={`/shipments/${encodeURIComponent(r.awb)}`}
                          className="inline-flex items-center gap-0.5 font-medium text-slate-900 hover:underline"
                        >
                          Detail
                          <ArrowUpRight className="h-3.5 w-3.5" />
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
