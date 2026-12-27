"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { RefreshCw } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { humanizeCode, StatusDot } from "@/components/StatusBadge";
import { api, MonitoringResponse } from "@/lib/api";

export default function ActivityMonitoringPage() {
  const [data, setData] = useState<MonitoringResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      setError(null);
      setData(await api.getMonitoring());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load activity");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <AppShell
      title="Activity"
      topAction={
        <button
          type="button"
          onClick={load}
          disabled={loading}
          className="press h-8 px-3 rounded-lg border border-line bg-surface text-[12px] font-medium text-ink hover:bg-canvas inline-flex items-center gap-1.5"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      }
    >
      {error && (
        <div className="mb-4 px-4 py-2.5 rounded-lg bg-crit-soft text-crit text-[12.5px]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-5">
        <div className="panel p-5">
          <div className="text-[12px] text-muted">Write exceptions</div>
          <div className="text-[26px] font-semibold text-ink tabular-nums mt-2">
            {data?.pending_or_failed_operations.length ?? 0}
          </div>
        </div>
        <div className="panel p-5">
          <div className="text-[12px] text-muted">Failed TMS calls</div>
          <div className="text-[26px] font-semibold text-ink tabular-nums mt-2">
            {data?.failed_tms_requests.length ?? 0}
          </div>
        </div>
        <div className="panel p-5">
          <div className="text-[12px] text-muted">Reminders sent</div>
          <div className="text-[26px] font-semibold text-accent tabular-nums mt-2">
            {data?.reminders_sent_total ?? 0}
          </div>
        </div>
      </div>

      <div className="space-y-4">
        <section className="panel overflow-hidden">
          <div className="px-5 py-3.5 border-b border-line text-[14px] font-semibold text-ink">
            Write-back exceptions
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[12.5px]">
              <thead className="border-b border-line text-[11.5px] font-medium text-muted bg-canvas/50">
                <tr>
                  <th className="px-4 py-2.5">Shipment ID</th>
                  <th className="px-4 py-2.5">Operation</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5">Attempts</th>
                  <th className="px-4 py-2.5">Error</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {!data || data.pending_or_failed_operations.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-8 text-center text-muted">
                      No pending or failed write-backs.
                    </td>
                  </tr>
                ) : (
                  data.pending_or_failed_operations.map((op) => (
                    <tr key={op.id} className="hover:bg-canvas/60">
                      <td className="px-4 py-3 font-mono">
                        <Link href={`/shipments/${encodeURIComponent(op.awb)}`} className="text-ink hover:text-accent">
                          {op.awb}
                        </Link>
                      </td>
                      <td className="px-4 py-3">{humanizeCode(op.operation_type)}</td>
                      <td className="px-4 py-3"><StatusDot value={op.status} /></td>
                      <td className="px-4 py-3 tabular-nums">{op.attempts}</td>
                      <td className="px-4 py-3 text-crit">{op.last_error || "—"}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>

        <section className="panel overflow-hidden">
          <div className="px-5 py-3.5 border-b border-line text-[14px] font-semibold text-ink">
            Active escalations
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[12.5px]">
              <thead className="border-b border-line text-[11.5px] font-medium text-muted bg-canvas/50">
                <tr>
                  <th className="px-4 py-2.5">Shipment ID</th>
                  <th className="px-4 py-2.5">State</th>
                  <th className="px-4 py-2.5">Owner</th>
                  <th className="px-4 py-2.5">Reminders</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {!data || data.escalations.length === 0 ? (
                  <tr>
                    <td colSpan={4} className="px-4 py-8 text-center text-muted">
                      No active escalations.
                    </td>
                  </tr>
                ) : (
                  data.escalations.map((esc) => (
                    <tr key={esc.conversation_id} className="hover:bg-canvas/60">
                      <td className="px-4 py-3 font-mono">
                        <Link href={`/shipments/${encodeURIComponent(esc.awb)}`} className="text-ink hover:text-accent">
                          {esc.awb}
                        </Link>
                      </td>
                      <td className="px-4 py-3"><StatusDot value={esc.state} /></td>
                      <td className="px-4 py-3"><StatusDot value={esc.owner} /></td>
                      <td className="px-4 py-3 tabular-nums">{esc.reminder_count}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>

        <section className="panel overflow-hidden">
          <div className="px-5 py-3.5 border-b border-line text-[14px] font-semibold text-ink">
            Failed TMS requests
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[12.5px]">
              <thead className="border-b border-line text-[11.5px] font-medium text-muted bg-canvas/50">
                <tr>
                  <th className="px-4 py-2.5">Endpoint</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5">Attempt</th>
                  <th className="px-4 py-2.5">Latency</th>
                  <th className="px-4 py-2.5">Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {!data || data.failed_tms_requests.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-8 text-center text-muted">
                      No failed requests recorded.
                    </td>
                  </tr>
                ) : (
                  data.failed_tms_requests.map((r) => (
                    <tr key={r.id} className="hover:bg-canvas/60">
                      <td className="px-4 py-3 font-mono text-[12px]">{r.method} {r.path_pattern}</td>
                      <td className="px-4 py-3 tabular-nums">{r.status_code ?? "NET"}</td>
                      <td className="px-4 py-3 tabular-nums">{r.attempt}</td>
                      <td className="px-4 py-3 tabular-nums text-muted">{r.latency_ms}ms</td>
                      <td className="px-4 py-3 tabular-nums text-muted">{new Date(r.created_at).toLocaleString()}</td>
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
