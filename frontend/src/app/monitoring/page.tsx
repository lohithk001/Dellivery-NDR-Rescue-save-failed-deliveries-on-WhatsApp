"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { RefreshCw } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { StatusBadge } from "@/components/StatusBadge";
import { api, MonitoringResponse } from "@/lib/api";

export default function MonitoringPage() {
  const [data, setData] = useState<MonitoringResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      setError(null);
      setData(await api.getMonitoring());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load monitoring");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <AppShell>
      <div className="flex items-end justify-between gap-3 mb-6">
        <div>
          <h1 className="text-[20px] font-semibold tracking-[-0.02em] text-zinc-900">
            Monitoring
          </h1>
          <p className="text-[13px] text-zinc-500 mt-0.5">
            Write-back exceptions, escalations, and PII-free outbound TMS telemetry.
          </p>
        </div>
        <button
          onClick={load}
          disabled={loading}
          className="btn-press inline-flex items-center gap-1.5 px-3 py-[7px] rounded-md bg-white border border-zinc-200/90 text-[12.5px] font-medium text-zinc-700 hover:bg-zinc-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="mb-4 px-3.5 py-2.5 rounded-lg bg-rose-50 border border-rose-200/80 text-rose-800 text-[12.5px]">
          {error}
        </div>
      )}

      <div className="bg-white border border-zinc-200/80 rounded-lg shadow-subtle grid grid-cols-1 md:grid-cols-3 divide-y md:divide-y-0 md:divide-x divide-zinc-200/70 mb-6">
        <div className="px-4 py-3.5">
          <div className="text-[11.5px] font-medium text-zinc-500">Pending / failed writes</div>
          {loading && !data ? (
            <div className="skeleton h-7 w-12 mt-1.5" />
          ) : (
            <div className="text-[22px] font-semibold tracking-[-0.02em] tabular-nums mt-1 text-zinc-900">
              {data?.pending_or_failed_operations.length ?? 0}
            </div>
          )}
        </div>
        <div className="px-4 py-3.5">
          <div className="text-[11.5px] font-medium text-zinc-500">Failed TMS requests</div>
          {loading && !data ? (
            <div className="skeleton h-7 w-12 mt-1.5" />
          ) : (
            <div className="text-[22px] font-semibold tracking-[-0.02em] tabular-nums mt-1 text-zinc-900">
              {data?.failed_tms_requests.length ?? 0}
            </div>
          )}
        </div>
        <div className="px-4 py-3.5">
          <div className="text-[11.5px] font-medium text-zinc-500">Reminders sent (max 1 / chat)</div>
          {loading && !data ? (
            <div className="skeleton h-7 w-12 mt-1.5" />
          ) : (
            <div className="text-[22px] font-semibold tracking-[-0.02em] tabular-nums mt-1 text-zinc-900">
              {data?.reminders_sent_total ?? 0}
            </div>
          )}
        </div>
      </div>

      <div className="space-y-5">
        <section className="bg-white border border-zinc-200/80 rounded-lg shadow-subtle overflow-hidden">
          <div className="px-4 py-3 border-b border-zinc-200/70 text-[13px] font-semibold text-zinc-900">
            Pending, ambiguous, or failed TMS operations
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[12px]">
              <thead className="bg-zinc-50/70 text-[11px] font-medium text-zinc-500 border-b border-zinc-200/70">
                <tr>
                  <th className="px-4 py-2.5">AWB</th>
                  <th className="px-4 py-2.5">Operation</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5">Attempts</th>
                  <th className="px-4 py-2.5">Idempotency key</th>
                  <th className="px-4 py-2.5">Error</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-100">
                {!data || data.pending_or_failed_operations.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-8 text-center text-zinc-400">
                      All TMS write operations are clean.
                    </td>
                  </tr>
                ) : (
                  data.pending_or_failed_operations.map((op) => (
                    <tr key={op.id} className="hover:bg-zinc-50/70 transition-colors">
                      <td className="px-4 py-2.5 font-mono">
                        <Link
                          href={`/shipments/${encodeURIComponent(op.awb)}`}
                          className="text-zinc-900 hover:underline underline-offset-2"
                        >
                          {op.awb}
                        </Link>
                      </td>
                      <td className="px-4 py-2.5 text-zinc-700">{op.operation_type.replaceAll("_", " ")}</td>
                      <td className="px-4 py-2.5"><StatusBadge value={op.status} /></td>
                      <td className="px-4 py-2.5 tabular-nums text-zinc-700">{op.attempts}</td>
                      <td className="px-4 py-2.5 font-mono text-[10.5px] text-zinc-500">{op.idempotency_key}</td>
                      <td className="px-4 py-2.5 text-rose-700">{op.last_error || "—"}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>

        <section className="bg-white border border-zinc-200/80 rounded-lg shadow-subtle overflow-hidden">
          <div className="px-4 py-3 border-b border-zinc-200/70 text-[13px] font-semibold text-zinc-900">
            Escalations, abuse closures & active takeovers
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[12px]">
              <thead className="bg-zinc-50/70 text-[11px] font-medium text-zinc-500 border-b border-zinc-200/70">
                <tr>
                  <th className="px-4 py-2.5">AWB</th>
                  <th className="px-4 py-2.5">State</th>
                  <th className="px-4 py-2.5">Owner</th>
                  <th className="px-4 py-2.5">Outcome</th>
                  <th className="px-4 py-2.5">Reminders</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-100">
                {!data || data.escalations.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-8 text-center text-zinc-400">
                      No active escalations.
                    </td>
                  </tr>
                ) : (
                  data.escalations.map((esc) => (
                    <tr key={esc.conversation_id} className="hover:bg-zinc-50/70 transition-colors">
                      <td className="px-4 py-2.5 font-mono">
                        <Link
                          href={`/shipments/${encodeURIComponent(esc.awb)}`}
                          className="text-zinc-900 hover:underline underline-offset-2"
                        >
                          {esc.awb}
                        </Link>
                      </td>
                      <td className="px-4 py-2.5"><StatusBadge value={esc.state} /></td>
                      <td className="px-4 py-2.5"><StatusBadge value={esc.owner} /></td>
                      <td className="px-4 py-2.5"><StatusBadge value={esc.outcome} /></td>
                      <td className="px-4 py-2.5 tabular-nums text-zinc-700">{esc.reminder_count}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>

        <section className="bg-white border border-zinc-200/80 rounded-lg shadow-subtle overflow-hidden">
          <div className="px-4 py-3 border-b border-zinc-200/70 text-[13px] font-semibold text-zinc-900">
            Recent failed outbound TMS requests
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[12px]">
              <thead className="bg-zinc-50/70 text-[11px] font-medium text-zinc-500 border-b border-zinc-200/70">
                <tr>
                  <th className="px-4 py-2.5">Endpoint</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5">Attempt</th>
                  <th className="px-4 py-2.5">Latency</th>
                  <th className="px-4 py-2.5">Error</th>
                  <th className="px-4 py-2.5">Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-100">
                {!data || data.failed_tms_requests.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-8 text-center text-zinc-400">
                      No failed TMS calls logged.
                    </td>
                  </tr>
                ) : (
                  data.failed_tms_requests.map((r) => (
                    <tr key={r.id} className="hover:bg-zinc-50/70 transition-colors">
                      <td className="px-4 py-2.5 font-mono text-[11.5px] text-zinc-800">
                        {r.method} {r.path_pattern}
                      </td>
                      <td className="px-4 py-2.5 tabular-nums">{r.status_code ?? "NET"}</td>
                      <td className="px-4 py-2.5 tabular-nums">{r.attempt}</td>
                      <td className="px-4 py-2.5 tabular-nums text-zinc-600">{r.latency_ms}ms</td>
                      <td className="px-4 py-2.5 text-rose-700">{r.error_summary || "—"}</td>
                      <td className="px-4 py-2.5 text-zinc-500 tabular-nums">
                        {new Date(r.created_at).toLocaleString()}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </AppShell>
  );
}
