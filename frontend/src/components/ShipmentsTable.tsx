"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { MessageSquare, Search, X } from "lucide-react";
import { LangTag, StatusDot, humanizeCode } from "@/components/StatusBadge";
import { api, ShipmentRow } from "@/lib/api";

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

function formatAttempt(row: ShipmentRow): string {
  const ts = row.attempted_at || row.updated_at;
  if (!ts) return `Attempt ${row.attempt_no}`;
  return `${new Date(ts).toLocaleDateString([], { month: "short", day: "numeric" })} (Attempt ${row.attempt_no})`;
}

export function ShipmentsTable({
  showLangFilter = true,
  refreshKey = 0,
}: {
  showLangFilter?: boolean;
  refreshKey?: number;
}) {
  const router = useRouter();
  const [rows, setRows] = useState<ShipmentRow[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [q, setQ] = useState("");
  const [reason, setReason] = useState("");
  const [status, setStatus] = useState("");
  const [language, setLanguage] = useState("");
  const hasFilters = Boolean(q || reason || status || language);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setError(null);
      const res = await api.listShipments({
        q,
        reason_code: reason,
        status,
        language,
        per_page: "50",
      });
      setRows(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load records");
    } finally {
      setLoading(false);
    }
  }, [q, reason, status, language]);

  useEffect(() => {
    const t = setTimeout(load, q ? 160 : 0);
    return () => clearTimeout(t);
  }, [load, q, refreshKey]);

  const clear = () => {
    setQ("");
    setReason("");
    setStatus("");
    setLanguage("");
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative flex-1 min-w-[200px] max-w-xs">
          <Search className="h-3.5 w-3.5 text-subtle absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search AWB or brand"
            aria-label="Search shipments"
            className="w-full h-9 pl-8 pr-3 rounded-lg bg-surface border border-line text-[12.5px] placeholder:text-subtle focus:outline-none focus:border-ink/30 transition-colors"
          />
        </div>
        <select
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          aria-label="Filter by failure reason"
          className="h-9 px-3 rounded-lg bg-surface border border-line text-[12.5px] text-ink focus:outline-none focus:border-ink/30 cursor-pointer"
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
          aria-label="Filter by status"
          className="h-9 px-3 rounded-lg bg-surface border border-line text-[12.5px] text-ink focus:outline-none focus:border-ink/30 cursor-pointer"
        >
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s ? humanizeCode(s) : "All statuses"}
            </option>
          ))}
        </select>
        {showLangFilter && (
          <select
            value={language}
            onChange={(e) => setLanguage(e.target.value)}
            aria-label="Filter by language"
            className="h-9 px-3 rounded-lg bg-surface border border-line text-[12.5px] text-ink focus:outline-none focus:border-ink/30 cursor-pointer"
          >
            {LANGS.map((l) => (
              <option key={l} value={l}>
                {l ? l.toUpperCase() : "All languages"}
              </option>
            ))}
          </select>
        )}
        {hasFilters && (
          <button
            type="button"
            onClick={clear}
            className="press inline-flex items-center gap-1 px-2.5 h-9 rounded-lg text-[12px] text-muted hover:text-ink"
          >
            <X className="h-3.5 w-3.5" />
            Clear
          </button>
        )}
        <span className="ml-auto text-[12px] text-muted tabular-nums">
          {total} {total === 1 ? "shipment" : "shipments"}
        </span>
      </div>

      {error && (
        <div className="px-4 py-2.5 rounded-lg bg-crit-soft text-crit text-[12.5px]">
          {error}
        </div>
      )}

      <div className="panel overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-line text-[11.5px] font-medium text-muted bg-canvas/50">
                <th className="px-4 py-3 whitespace-nowrap">Shipment ID</th>
                <th className="px-4 py-3 whitespace-nowrap">Customer</th>
                <th className="px-4 py-3 whitespace-nowrap">Failure Reason</th>
                <th className="px-4 py-3 whitespace-nowrap">Brand</th>
                <th className="px-4 py-3 whitespace-nowrap">Last Attempt</th>
                <th className="px-4 py-3 whitespace-nowrap">Recovery Status</th>
                <th className="px-4 py-3 whitespace-nowrap text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line text-[12.5px]">
              {loading ? (
                Array.from({ length: 6 }).map((_, i) => (
                  <tr key={i}>
                    <td className="px-4 py-3.5"><div className="skeleton h-4 w-28" /></td>
                    <td className="px-4 py-3.5"><div className="skeleton h-4 w-24" /></td>
                    <td className="px-4 py-3.5"><div className="skeleton h-4 w-32" /></td>
                    <td className="px-4 py-3.5"><div className="skeleton h-4 w-20" /></td>
                    <td className="px-4 py-3.5"><div className="skeleton h-4 w-24" /></td>
                    <td className="px-4 py-3.5"><div className="skeleton h-4 w-20" /></td>
                    <td className="px-4 py-3.5"><div className="skeleton h-4 w-12 ml-auto" /></td>
                  </tr>
                ))
              ) : rows.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-6 py-12 text-center text-[13px] text-muted">
                    {hasFilters ? "No matching shipments." : "No shipments synced yet."}
                  </td>
                </tr>
              ) : (
                rows.map((r) => (
                  <tr
                    key={r.id}
                    tabIndex={0}
                    role="link"
                    onClick={() => router.push(`/shipments/${encodeURIComponent(r.awb)}`)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        router.push(`/shipments/${encodeURIComponent(r.awb)}`);
                      }
                    }}
                    className="cursor-pointer transition-colors duration-100 hover:bg-canvas/70"
                  >
                    <td className="px-4 py-3 font-mono font-medium text-ink whitespace-nowrap">
                      {r.awb}
                    </td>
                    <td className="px-4 py-3">
                      <div className="text-ink truncate max-w-[160px]">{r.customer_name}</div>
                      <div className="text-[11px] text-muted tabular-nums">{r.customer_phone_masked}</div>
                    </td>
                    <td className="px-4 py-3 text-ink whitespace-nowrap">
                      {humanizeCode(r.reason_code)}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <div className="text-ink">{r.brand}</div>
                      <LangTag value={r.language} />
                    </td>
                    <td className="px-4 py-3 text-muted tabular-nums whitespace-nowrap">
                      {formatAttempt(r)}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <StatusDot value={r.outcome || r.status} />
                    </td>
                    <td
                      className="px-4 py-3 text-right whitespace-nowrap"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <div className="inline-flex items-center gap-3 text-[12px]">
                        {r.conversation_id && (
                          <Link
                            href={`/chat/${r.conversation_id}`}
                            title="Open chat"
                            aria-label={`Open chat for ${r.awb}`}
                            className="p-1.5 -m-1.5 text-subtle hover:text-accent transition-colors"
                          >
                            <MessageSquare className="h-4 w-4" />
                          </Link>
                        )}
                        <Link
                          href={`/shipments/${encodeURIComponent(r.awb)}`}
                          className="font-medium text-accent hover:text-accent-hover transition-colors"
                        >
                          Open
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
    </div>
  );
}
