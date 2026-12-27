"use client";

import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { humanizeCode } from "@/components/StatusBadge";
import { api, OpsMetrics } from "@/lib/api";

function BarList({
  title,
  counts,
  useAccent,
}: {
  title: string;
  counts: Record<string, number>;
  useAccent?: boolean;
}) {
  const entries = Object.entries(counts)
    .filter(([, v]) => v > 0)
    .sort((a, b) => b[1] - a[1]);
  const max = Math.max(...entries.map(([, v]) => v), 1);

  return (
    <section className="panel p-5">
      <h2 className="text-[14px] font-semibold text-ink mb-4">{title}</h2>
      {entries.length === 0 ? (
        <div className="py-8 text-center text-[12.5px] text-muted">
          No records yet.
        </div>
      ) : (
        <div className="space-y-3">
          {entries.map(([key, val], idx) => (
            <div key={key}>
              <div className="flex items-center justify-between text-[12.5px] mb-1">
                <span className="text-ink truncate pr-3">{humanizeCode(key)}</span>
                <span className="font-medium tabular-nums text-ink">{val}</span>
              </div>
              <div className="h-1.5 w-full rounded-full bg-canvas overflow-hidden">
                <div
                  className="h-full rounded-full transition-[width] duration-500 ease-out"
                  style={{
                    width: `${(val / max) * 100}%`,
                    backgroundColor:
                      useAccent && idx === 0
                        ? "#EB6840"
                        : idx === 0
                        ? "#202020"
                        : "#D8D8D3",
                  }}
                />
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

export default function AnalyticsPage() {
  const [metrics, setMetrics] = useState<OpsMetrics | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getMetrics()
      .then(setMetrics)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load"));
  }, []);

  return (
    <AppShell title="Analytics">
      {error && (
        <div className="mb-4 px-4 py-2.5 rounded-lg bg-crit-soft text-crit text-[12.5px]">
          {error}
        </div>
      )}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-5">
        <div className="panel p-5">
          <div className="text-[12px] text-muted">Rescue rate</div>
          <div className="text-[28px] font-semibold text-accent tracking-[-0.03em] mt-2 tabular-nums">
            {metrics?.rescue_pct ?? 0}%
          </div>
        </div>
        <div className="panel p-5">
          <div className="text-[12px] text-muted">Average resolve time</div>
          <div className="text-[28px] font-semibold text-ink tracking-[-0.03em] mt-2 tabular-nums">
            {metrics?.avg_time_to_resolve_minutes != null
              ? `${metrics.avg_time_to_resolve_minutes}m`
              : "—"}
          </div>
        </div>
        <div className="panel p-5">
          <div className="text-[12px] text-muted">Cost per rescued</div>
          <div className="text-[28px] font-semibold text-ink tracking-[-0.03em] mt-2 tabular-nums">
            {metrics?.cost_per_rescued_inr != null
              ? `₹${metrics.cost_per_rescued_inr}`
              : "—"}
          </div>
        </div>
        <div className="panel p-5">
          <div className="text-[12px] text-muted">Estimated spend</div>
          <div className="text-[28px] font-semibold text-ink tracking-[-0.03em] mt-2 tabular-nums">
            ₹{metrics?.total_cost_inr ?? 0}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 mb-5">
        <BarList title="Failure reasons" counts={metrics?.by_reason || {}} />
        <BarList title="Outcomes" counts={metrics?.by_outcome || {}} useAccent />
        <BarList title="Brands" counts={metrics?.by_brand || {}} />
      </div>

      <section className="panel p-5">
        <h2 className="text-[14px] font-semibold text-ink mb-4">
          TMS write-back health
        </h2>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <div>
            <div className="text-muted text-[12px]">Succeeded</div>
            <div className="text-[22px] font-semibold text-ok tabular-nums mt-1">
              {metrics?.tms_ops.succeeded ?? 0}
            </div>
          </div>
          <div>
            <div className="text-muted text-[12px]">Reconciled</div>
            <div className="text-[22px] font-semibold text-ink tabular-nums mt-1">
              {metrics?.tms_ops.reconciled ?? 0}
            </div>
          </div>
          <div>
            <div className="text-muted text-[12px]">Ambiguous</div>
            <div className="text-[22px] font-semibold text-warn tabular-nums mt-1">
              {metrics?.tms_ops.ambiguous ?? 0}
            </div>
          </div>
          <div>
            <div className="text-muted text-[12px]">Failed</div>
            <div className="text-[22px] font-semibold text-crit tabular-nums mt-1">
              {metrics?.tms_ops.failed ?? 0}
            </div>
          </div>
        </div>
      </section>
    </AppShell>
  );
}
