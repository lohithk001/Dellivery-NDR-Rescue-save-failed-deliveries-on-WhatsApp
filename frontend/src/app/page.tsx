"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { AppShell, SyncButton } from "@/components/AppShell";
import { humanizeCode, StatusDot } from "@/components/StatusBadge";
import { api, OpsMetrics, ShipmentRow } from "@/lib/api";

function getGreeting(): string {
  const hr = new Date().getHours();
  if (hr < 12) return "Good morning";
  if (hr < 17) return "Good afternoon";
  return "Good evening";
}

function MetricCard({
  label,
  value,
  sub,
  accent,
  loading,
}: {
  label: string;
  value: string | number;
  sub: string;
  accent?: boolean;
  loading?: boolean;
}) {
  return (
    <div className="panel p-5">
      <div className="text-[12px] font-medium text-muted">{label}</div>
      {loading ? (
        <>
          <div className="skeleton h-8 w-20 mt-2.5" />
          <div className="skeleton h-3 w-24 mt-2.5" />
        </>
      ) : (
        <>
          <div
            className={`text-[30px] font-semibold tracking-[-0.03em] leading-none mt-2.5 tabular-nums ${
              accent ? "text-accent" : "text-ink"
            }`}
          >
            {value}
          </div>
          <div className="text-[12px] text-muted mt-2.5 tabular-nums">{sub}</div>
        </>
      )}
    </div>
  );
}

function HorizontalBars({
  counts,
  accentMode,
}: {
  counts: Record<string, number>;
  accentMode?: boolean;
}) {
  const entries = Object.entries(counts)
    .filter(([, v]) => v > 0)
    .sort((a, b) => b[1] - a[1]);
  const max = Math.max(...entries.map(([, v]) => v), 1);
  const total = entries.reduce((sum, [, v]) => sum + v, 0);

  if (entries.length === 0) {
    return (
      <div className="py-12 text-center text-[12.5px] text-muted">
        Sync TMS to load delivery data.
      </div>
    );
  }

  return (
    <div className="space-y-3.5">
      {entries.map(([key, val], idx) => {
        const width = Math.round((val / max) * 100);
        const share = total > 0 ? Math.round((val / total) * 100) : 0;
        const fill = accentMode
          ? idx === 0
            ? "#EB6840"
            : "#E8AE9B"
          : idx === 0
          ? "#202020"
          : idx === 1
          ? "#EB6840"
          : "#D8D8D3";
        return (
          <div key={key}>
            <div className="flex items-center justify-between text-[12.5px] mb-1.5">
              <span className="text-ink truncate pr-3">{humanizeCode(key)}</span>
              <span className="tabular-nums text-muted shrink-0">
                <span className="text-ink font-medium mr-2">{val}</span>
                {share}%
              </span>
            </div>
            <div className="h-2 w-full rounded-full bg-canvas overflow-hidden">
              <div
                className="h-full rounded-full transition-[width] duration-500 ease-out"
                style={{ width: `${width}%`, backgroundColor: fill }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export default function OverviewPage() {
  const [metrics, setMetrics] = useState<OpsMetrics | null>(null);
  const [recent, setRecent] = useState<ShipmentRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [polling, setPolling] = useState(false);
  const [chartMode, setChartMode] = useState<"reason" | "outcome">("reason");
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [greeting, setGreeting] = useState("Welcome");

  useEffect(() => {
    setGreeting(getGreeting());
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setError(null);
      const [m, list] = await Promise.all([
        api.getMetrics(),
        api.listShipments({ per_page: "20" }),
      ]);
      setMetrics(m);
      setRecent(list.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Backend unavailable");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleSync = async () => {
    setPolling(true);
    setNotice(null);
    setError(null);
    try {
      const res = await api.pollTms();
      if (res.status === "OK") {
        setNotice(`Synced ${res.ingested} new shipments.`);
        await load();
      } else {
        setError(res.error || "Sync failed");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sync failed");
    } finally {
      setPolling(false);
    }
  };

  const exceptions = recent
    .filter((r) =>
      ["ESCALATED_OPS", "RTO_CONFIRMED", "CLOSED_ABUSE", "HUMAN_TAKEOVER", "OPEN"].includes(
        r.status
      )
    )
    .slice(0, 5);

  const activity = recent.slice(0, 5);
  const showSkeleton = loading && !metrics;
  const summaryLine = metrics
    ? `${metrics.pending} pending, ${metrics.rescued} rescued`
    : "Loading shipment status";

  return (
    <AppShell title="Overview" topAction={<SyncButton polling={polling} onClick={handleSync} />}>
      <div className="mb-6">
        <h1 className="text-[24px] font-semibold tracking-[-0.025em] text-ink">
          {greeting}, Operations
        </h1>
        <p className="text-[13px] text-muted mt-1 tabular-nums">{summaryLine}</p>
      </div>

      {notice && (
        <div className="mb-5 px-4 py-2.5 rounded-lg bg-ok-soft text-ok text-[12.5px] font-medium">
          {notice}
        </div>
      )}
      {error && (
        <div className="mb-5 px-4 py-2.5 rounded-lg bg-crit-soft text-crit text-[12.5px]">
          {error}
        </div>
      )}

      {/* Four metric cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-5">
        <MetricCard
          loading={showSkeleton}
          label="Total Shipments"
          value={metrics?.total_ndrs ?? 0}
          sub={`${metrics?.pending ?? 0} open`}
        />
        <MetricCard
          loading={showSkeleton}
          label="Successful Deliveries"
          value={metrics?.resolved ?? 0}
          sub={`${metrics?.contacted ?? 0} contacted`}
        />
        <MetricCard
          loading={showSkeleton}
          label="Failed Deliveries"
          value={metrics ? metrics.rto_confirmed + metrics.escalated : 0}
          sub={`${metrics?.rto_confirmed ?? 0} RTO`}
        />
        <MetricCard
          loading={showSkeleton}
          label="Rescued Shipments"
          value={metrics?.rescued ?? 0}
          sub={`${metrics?.rescue_pct ?? 0}% rate`}
          accent
        />
      </div>

      {/* Asymmetric grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-8 space-y-4">
          <section className="panel p-5">
            <div className="flex items-center justify-between gap-3 mb-5">
              <h2 className="text-[14px] font-semibold text-ink">
                Delivery performance
              </h2>
              <div className="inline-flex p-1 rounded-[10px] bg-canvas border border-line text-[11.5px] font-medium">
                <button
                  type="button"
                  onClick={() => setChartMode("reason")}
                  className={`press px-2.5 py-1 rounded-[6px] ${
                    chartMode === "reason"
                      ? "bg-surface text-ink"
                      : "text-muted hover:text-ink"
                  }`}
                >
                  Reason
                </button>
                <button
                  type="button"
                  onClick={() => setChartMode("outcome")}
                  className={`press px-2.5 py-1 rounded-[6px] ${
                    chartMode === "outcome"
                      ? "bg-surface text-ink"
                      : "text-muted hover:text-ink"
                  }`}
                >
                  Outcome
                </button>
              </div>
            </div>

            {showSkeleton ? (
              <div className="space-y-4">
                <div className="skeleton h-6 w-full" />
                <div className="skeleton h-6 w-4/5" />
                <div className="skeleton h-6 w-3/5" />
              </div>
            ) : (
              <HorizontalBars
                counts={
                  chartMode === "reason"
                    ? metrics?.by_reason || {}
                    : metrics?.by_outcome || {}
                }
                accentMode={chartMode === "outcome"}
              />
            )}
          </section>

          <section className="panel overflow-hidden">
            <div className="px-5 py-3.5 border-b border-line flex items-center justify-between">
              <h2 className="text-[14px] font-semibold text-ink">
                Recent delivery exceptions
              </h2>
              <Link
                href="/ndr"
                className="inline-flex items-center gap-1 text-[12px] font-medium text-accent hover:text-accent-hover transition-colors"
              >
                View all
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
            {exceptions.length === 0 ? (
              <div className="px-5 py-10 text-center text-[12.5px] text-muted">
                No active exceptions.
              </div>
            ) : (
              <div className="divide-y divide-line">
                {exceptions.map((row) => (
                  <Link
                    key={row.id}
                    href={`/shipments/${encodeURIComponent(row.awb)}`}
                    className="px-5 py-3 flex items-center justify-between gap-4 hover:bg-canvas/70 transition-colors"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-3">
                        <span className="font-mono text-[12.5px] font-medium text-ink">
                          {row.awb}
                        </span>
                        <span className="text-[12px] text-muted truncate">
                          {row.customer_name}
                        </span>
                      </div>
                      <div className="text-[11.5px] text-muted mt-0.5 truncate">
                        {humanizeCode(row.reason_code)}
                      </div>
                    </div>
                    <StatusDot value={row.outcome || row.status} />
                  </Link>
                ))}
              </div>
            )}
          </section>
        </div>

        <div className="lg:col-span-4 space-y-4">
          <section className="panel p-5">
            <h2 className="text-[14px] font-semibold text-ink mb-4">
              Operational summary
            </h2>
            <dl className="space-y-3 text-[12.5px]">
              <div className="flex items-center justify-between">
                <dt className="text-muted">Rescue rate</dt>
                <dd className="font-medium text-accent tabular-nums">
                  {metrics?.rescue_pct ?? 0}%
                </dd>
              </div>
              <div className="flex items-center justify-between">
                <dt className="text-muted">Median resolve time</dt>
                <dd className="font-medium text-ink tabular-nums">
                  {metrics?.median_time_to_resolve_minutes != null
                    ? `${metrics.median_time_to_resolve_minutes}m`
                    : "—"}
                </dd>
              </div>
              <div className="flex items-center justify-between">
                <dt className="text-muted">Cost per rescued</dt>
                <dd className="font-medium text-ink tabular-nums">
                  {metrics?.cost_per_rescued_inr != null
                    ? `₹${metrics.cost_per_rescued_inr}`
                    : "—"}
                </dd>
              </div>
              <div className="h-px bg-line my-2" />
              <div className="flex items-center justify-between">
                <dt className="text-muted">Writes confirmed</dt>
                <dd className="font-medium text-ok tabular-nums">
                  {metrics?.tms_ops.succeeded ?? 0}
                </dd>
              </div>
              <div className="flex items-center justify-between">
                <dt className="text-muted">Reconciled</dt>
                <dd className="font-medium text-ink tabular-nums">
                  {metrics?.tms_ops.reconciled ?? 0}
                </dd>
              </div>
              <div className="flex items-center justify-between">
                <dt className="text-muted">Write exceptions</dt>
                <dd
                  className={`font-medium tabular-nums ${
                    (metrics?.tms_ops.ambiguous ?? 0) + (metrics?.tms_ops.failed ?? 0) > 0
                      ? "text-crit"
                      : "text-ink"
                  }`}
                >
                  {(metrics?.tms_ops.ambiguous ?? 0) + (metrics?.tms_ops.failed ?? 0)}
                </dd>
              </div>
            </dl>
          </section>

          <section className="panel overflow-hidden">
            <div className="px-5 py-3.5 border-b border-line flex items-center justify-between">
              <h2 className="text-[14px] font-semibold text-ink">
                Recovery activity
              </h2>
              <Link
                href="/monitoring"
                className="text-[12px] font-medium text-muted hover:text-ink transition-colors"
              >
                All
              </Link>
            </div>
            {activity.length === 0 ? (
              <div className="px-5 py-10 text-center text-[12.5px] text-muted">
                No recent activity.
              </div>
            ) : (
              <div className="divide-y divide-line">
                {activity.map((r) => (
                  <Link
                    key={r.id}
                    href={`/shipments/${encodeURIComponent(r.awb)}`}
                    className="px-5 py-3 flex items-center justify-between gap-3 hover:bg-canvas/70 transition-colors"
                  >
                    <div className="min-w-0">
                      <div className="font-mono text-[12px] font-medium text-ink truncate">
                        {r.awb}
                      </div>
                      <div className="text-[11.5px] text-muted mt-0.5 truncate">
                        {r.brand}
                      </div>
                    </div>
                    <StatusDot value={r.outcome || r.status} />
                  </Link>
                ))}
              </div>
            )}
          </section>
        </div>
      </div>
    </AppShell>
  );
}
