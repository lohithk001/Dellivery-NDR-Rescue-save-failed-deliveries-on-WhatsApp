"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { StatusBadge } from "@/components/StatusBadge";
import { api, MonitoringResponse } from "@/lib/api";

export default function MonitoringPage() {
  const [data, setData] = useState<MonitoringResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getMonitoring()
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load monitoring"));
  }, []);

  return (
    <AppShell>
      <div className="mb-6">
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">
          Reliability & Escalations Monitoring
        </h1>
        <p className="text-sm text-slate-500 mt-0.5">
          Failed TMS calls, ambiguous/pending write-backs, active human escalations, and reminder count.
        </p>
      </div>

      {error && (
        <div className="mb-4 px-3.5 py-2 rounded-md bg-rose-50 border border-rose-200 text-rose-800 text-xs">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mb-6">
        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <div className="text-xs text-slate-500">Pending / Failed TMS Writes</div>
          <div className="text-2xl font-semibold tabular-nums mt-1">
            {data?.pending_or_failed_operations.length ?? "—"}
          </div>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <div className="text-xs text-slate-500">Failed Outbound TMS Requests</div>
          <div className="text-2xl font-semibold tabular-nums mt-1">
            {data?.failed_tms_requests.length ?? "—"}
          </div>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <div className="text-xs text-slate-500">Total Reminders Sent (Max 1 / chat)</div>
          <div className="text-2xl font-semibold tabular-nums mt-1">
            {data?.reminders_sent_total ?? "—"}
          </div>
        </div>
      </div>

      <div className="space-y-5">
        <section className="bg-white border border-slate-200 rounded-lg overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 text-sm font-semibold text-slate-900">
            Pending / Ambiguous / Failed TMS Operations
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-[11px] uppercase text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="px-4 py-2">AWB</th>
                  <th className="px-4 py-2">Operation</th>
                  <th className="px-4 py-2">Status</th>
                  <th className="px-4 py-2">Attempts</th>
                  <th className="px-4 py-2">Idempotency Key</th>
                  <th className="px-4 py-2">Last Error</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {!data || data.pending_or_failed_operations.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-6 text-center text-slate-400">
                      All TMS write operations are clean.
                    </td>
                  </tr>
                ) : (
                  data.pending_or_failed_operations.map((op) => (
                    <tr key={op.id}>
                      <td className="px-4 py-2 font-mono">
                        <Link href={`/shipments/${encodeURIComponent(op.awb)}`} className="underline">
                          {op.awb}
                        </Link>
                      </td>
                      <td className="px-4 py-2">{op.operation_type}</td>
                      <td className="px-4 py-2">
                        <StatusBadge value={op.status} />
                      </td>
                      <td className="px-4 py-2 tabular-nums">{op.attempts}</td>
                      <td className="px-4 py-2 font-mono text-[10px] text-slate-500">
                        {op.idempotency_key}
                      </td>
                      <td className="px-4 py-2 text-rose-700">{op.last_error || "—"}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>

        <section className="bg-white border border-slate-200 rounded-lg overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 text-sm font-semibold text-slate-900">
            Escalations, Abuse Closures & Human Takeovers
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-[11px] uppercase text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="px-4 py-2">AWB</th>
                  <th className="px-4 py-2">State</th>
                  <th className="px-4 py-2">Owner</th>
                  <th className="px-4 py-2">Outcome</th>
                  <th className="px-4 py-2">Reminders</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {!data || data.escalations.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-6 text-center text-slate-400">
                      No active escalations.
                    </td>
                  </tr>
                ) : (
                  data.escalations.map((esc) => (
                    <tr key={esc.conversation_id}>
                      <td className="px-4 py-2 font-mono">
                        <Link href={`/shipments/${encodeURIComponent(esc.awb)}`} className="underline">
                          {esc.awb}
                        </Link>
                      </td>
                      <td className="px-4 py-2">
                        <StatusBadge value={esc.state} />
                      </td>
                      <td className="px-4 py-2">
                        <StatusBadge value={esc.owner} />
                      </td>
                      <td className="px-4 py-2">
                        <StatusBadge value={esc.outcome} />
                      </td>
                      <td className="px-4 py-2 tabular-nums">{esc.reminder_count}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>

        <section className="bg-white border border-slate-200 rounded-lg overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 text-sm font-semibold text-slate-900">
            Recent Failed TMS HTTP Calls (PII-free telemetry)
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-[11px] uppercase text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="px-4 py-2">Method / Path</th>
                  <th className="px-4 py-2">Status</th>
                  <th className="px-4 py-2">Attempt</th>
                  <th className="px-4 py-2">Latency</th>
                  <th className="px-4 py-2">Error</th>
                  <th className="px-4 py-2">Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {!data || data.failed_tms_requests.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-6 text-center text-slate-400">
                      No failed outbound TMS requests logged.
                    </td>
                  </tr>
                ) : (
                  data.failed_tms_requests.map((r) => (
                    <tr key={r.id}>
                      <td className="px-4 py-2 font-mono">
                        {r.method} {r.path_pattern}
                      </td>
                      <td className="px-4 py-2 tabular-nums">{r.status_code ?? "NET"}</td>
                      <td className="px-4 py-2 tabular-nums">{r.attempt}</td>
                      <td className="px-4 py-2 tabular-nums">{r.latency_ms}ms</td>
                      <td className="px-4 py-2 text-rose-700">{r.error_summary || "—"}</td>
                      <td className="px-4 py-2 text-slate-500">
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
