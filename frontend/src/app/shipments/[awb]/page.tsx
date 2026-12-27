"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import {
  ArrowLeft,
  Bell,
  Bot,
  Check,
  Copy,
  MessageSquare,
  Send,
  UserCheck,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { humanizeCode, LangTag, StatusDot } from "@/components/StatusBadge";
import { api, ShipmentDetailResponse } from "@/lib/api";

function CopyIcon({ value }: { value: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      onClick={() => {
        navigator.clipboard?.writeText(value).catch(() => {});
        setCopied(true);
        setTimeout(() => setCopied(false), 1200);
      }}
      aria-label="Copy"
      className="press h-7 w-7 inline-flex items-center justify-center rounded-md text-subtle hover:text-ink hover:bg-canvas"
    >
      {copied ? <Check className="h-3.5 w-3.5 text-ok" /> : <Copy className="h-3.5 w-3.5" />}
    </button>
  );
}

export default function ShipmentDetailPage() {
  const params = useParams<{ awb: string }>();
  const awb = decodeURIComponent(params.awb || "");
  const [data, setData] = useState<ShipmentDetailResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [opName, setOpName] = useState("Operations");
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmTakeover, setConfirmTakeover] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  const load = useCallback(async () => {
    try {
      setError(null);
      setData(await api.getShipmentDetail(awb));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load shipment");
    }
  }, [awb]);

  useEffect(() => {
    if (awb) load();
  }, [awb, load]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [data?.conversation?.messages.length]);

  const handleToggleOwner = async () => {
    if (!data?.conversation) return;
    setBusy(true);
    setConfirmTakeover(false);
    try {
      if (data.conversation.owner === "HUMAN") {
        await api.release(data.conversation.id, opName);
      } else {
        await api.takeover(data.conversation.id, opName);
      }
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update ownership");
    } finally {
      setBusy(false);
    }
  };

  const handleSend = async () => {
    if (!data?.conversation || !draft.trim()) return;
    setBusy(true);
    try {
      await api.sendOperatorMessage(data.conversation.id, draft.trim(), opName);
      setDraft("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send message");
    } finally {
      setBusy(false);
    }
  };

  const handleReminder = async () => {
    if (!data?.conversation) return;
    setBusy(true);
    try {
      await api.triggerReminder(data.conversation.id);
      await load();
    } finally {
      setBusy(false);
    }
  };

  const conv = data?.conversation;
  const s = data?.shipment;

  return (
    <AppShell
      title={awb || "Shipment Details"}
      topAction={
        conv ? (
          <Link
            href={`/chat/${conv.id}`}
            className="press inline-flex items-center gap-1.5 px-3 h-8 rounded-lg bg-surface border border-line text-[12px] font-medium text-ink hover:bg-canvas"
          >
            <MessageSquare className="h-3.5 w-3.5 text-accent" />
            Customer chat
          </Link>
        ) : undefined
      }
    >
      <div className="mb-4">
        <Link
          href="/ndr"
          className="inline-flex items-center gap-1.5 text-[12.5px] font-medium text-muted hover:text-ink transition-colors"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          NDR Management
        </Link>
      </div>

      {error && (
        <div className="mb-4 px-4 py-2.5 rounded-lg bg-crit-soft text-crit text-[12.5px]">
          {error}
        </div>
      )}

      {!s ? (
        <div className="space-y-4">
          <div className="skeleton h-32 w-full rounded-[12px]" />
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <div className="lg:col-span-7 skeleton h-96 rounded-[12px]" />
            <div className="lg:col-span-5 skeleton h-96 rounded-[12px]" />
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          <section className="panel p-5">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="text-[20px] font-mono font-semibold text-ink tracking-tight">
                    {s.awb}
                  </h1>
                  <CopyIcon value={s.awb} />
                  <StatusDot value={s.outcome || s.status} />
                </div>
                <p className="text-[12.5px] text-muted mt-1">
                  {humanizeCode(s.reason_code)}
                  {s.courier_remark ? `: ${s.courier_remark}` : ""}
                </p>
              </div>
              <div className="text-left sm:text-right">
                <div className="text-[16px] font-semibold text-ink tabular-nums">
                  ₹{s.cod_amount} <span className="text-[12px] font-normal text-muted">{s.payment_mode}</span>
                </div>
                <div className="text-[12px] text-muted mt-0.5">
                  Attempt {s.attempt_no}, <LangTag value={s.language} />
                </div>
              </div>
            </div>

            <dl className="mt-5 pt-4 border-t border-line grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-[12.5px]">
              <div>
                <dt className="text-[11px] text-muted mb-0.5">Customer</dt>
                <dd className="text-ink font-medium">{s.customer_name}</dd>
                <dd className="text-[11.5px] text-muted tabular-nums">{s.customer_phone_masked}</dd>
              </div>
              <div>
                <dt className="text-[11px] text-muted mb-0.5">Delivery address</dt>
                <dd className="text-ink leading-snug">
                  {s.address_line1}
                  {s.address_landmark ? `, near ${s.address_landmark}` : ""}, {s.city} {s.pincode}
                </dd>
              </div>
              <div>
                <dt className="text-[11px] text-muted mb-0.5">Brand</dt>
                <dd className="text-ink">{s.brand}</dd>
                <dd className="text-[11.5px] text-muted">
                  {(s.items || []).map((it) => `${it.name} × ${it.qty ?? 1}`).join(", ") || s.ndr_id}
                </dd>
              </div>
              <div>
                <dt className="text-[11px] text-muted mb-0.5">Last attempt</dt>
                <dd className="text-ink tabular-nums">
                  {s.attempted_at ? new Date(s.attempted_at).toLocaleString() : "—"}
                </dd>
                <dd className="text-[11.5px] text-muted tabular-nums">
                  Reminders {conv?.reminder_count ?? 0}/1
                </dd>
              </div>
            </dl>
          </section>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
            <section className="lg:col-span-7 panel flex flex-col overflow-hidden">
              <div className="px-5 py-3.5 border-b border-line flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-3">
                  <h2 className="text-[14px] font-semibold text-ink">Conversation</h2>
                  {conv && <StatusDot value={conv.owner} />}
                </div>
                {conv && (
                  <div className="flex items-center gap-2">
                    <input
                      value={opName}
                      onChange={(e) => setOpName(e.target.value)}
                      className="h-8 px-2.5 text-[12px] rounded-lg border border-line bg-canvas/50 w-28 focus:outline-none focus:bg-surface focus:border-ink/30"
                      aria-label="Operator name"
                    />
                    <button
                      type="button"
                      onClick={handleReminder}
                      disabled={busy || conv.opted_out}
                      className="press h-8 px-2.5 rounded-lg border border-line bg-surface text-[12px] font-medium text-ink hover:bg-canvas disabled:opacity-40 inline-flex items-center gap-1"
                    >
                      <Bell className="h-3.5 w-3.5" />
                      Remind
                    </button>
                    <button
                      type="button"
                      onClick={() => setConfirmTakeover(true)}
                      disabled={busy}
                      className={`press h-8 px-3 rounded-lg text-[12px] font-medium inline-flex items-center gap-1.5 disabled:opacity-50 ${
                        conv.owner === "HUMAN"
                          ? "bg-warn-soft text-warn"
                          : "bg-accent text-white hover:bg-accent-hover"
                      }`}
                    >
                      {conv.owner === "HUMAN" ? (
                        <>
                          <Bot className="h-3.5 w-3.5" />
                          Return to bot
                        </>
                      ) : (
                        <>
                          <UserCheck className="h-3.5 w-3.5" />
                          Take over
                        </>
                      )}
                    </button>
                  </div>
                )}
              </div>

              {confirmTakeover && conv && (
                <div className="px-5 py-2.5 bg-accent-soft border-b border-line flex items-center justify-between gap-3 text-[12px] animate-menu-in">
                  <span className="text-ink">
                    {conv.owner === "HUMAN"
                      ? "Resume automated replies?"
                      : "Pause automation and assign this chat to you?"}
                  </span>
                  <div className="flex items-center gap-2 shrink-0">
                    <button
                      type="button"
                      onClick={() => setConfirmTakeover(false)}
                      className="press px-2.5 py-1 rounded-md text-muted hover:text-ink"
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      onClick={handleToggleOwner}
                      className="press px-3 py-1 rounded-md bg-ink text-white font-medium"
                    >
                      Confirm
                    </button>
                  </div>
                </div>
              )}

              {conv?.opted_out && (
                <div className="px-5 py-2 bg-canvas border-b border-line text-[12px] text-muted">
                  Opted out via STOP.
                </div>
              )}

              <div className="p-5 space-y-3 min-h-[280px] max-h-[480px] overflow-y-auto bg-canvas/40">
                {!conv ? (
                  <div className="text-[12.5px] text-muted text-center py-12">
                    No conversation started.
                  </div>
                ) : (
                  conv.messages.map((m) => {
                    const isCustomer = m.sender === "CUSTOMER";
                    const isOp = m.sender === "OPERATOR";
                    return (
                      <div
                        key={m.id}
                        className={`flex ${isCustomer ? "justify-end" : "justify-start"}`}
                      >
                        <div
                          className={`max-w-[82%] rounded-xl px-3.5 py-2.5 text-[12.5px] leading-relaxed border ${
                            isCustomer
                              ? "bg-accent-soft border-accent/20 text-ink"
                              : isOp
                              ? "bg-warn-soft border-warn/20 text-ink"
                              : "bg-surface border-line text-ink"
                          }`}
                        >
                          <div className="flex items-center gap-2 mb-1 text-[10.5px] text-muted">
                            <span className="font-medium">
                              {isOp ? m.operator_name || "Operator" : isCustomer ? "Customer" : "Agent"}
                              {m.is_reminder ? " (reminder)" : ""}
                            </span>
                            <span className="tabular-nums">
                              {new Date(m.created_at).toLocaleTimeString([], {
                                hour: "2-digit",
                                minute: "2-digit",
                              })}
                            </span>
                          </div>
                          <div className="whitespace-pre-wrap">{m.text}</div>
                        </div>
                      </div>
                    );
                  })
                )}
                <div ref={bottomRef} />
              </div>

              {conv && (
                <div className="p-3 bg-surface border-t border-line flex items-center gap-2">
                  <input
                    value={draft}
                    onChange={(e) => setDraft(e.target.value)}
                    disabled={conv.opted_out || busy}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") handleSend();
                    }}
                    placeholder={conv.opted_out ? "Messaging blocked" : "Reply as operator"}
                    className="flex-1 h-9 px-3 rounded-lg bg-canvas/50 border border-line text-[12.5px] focus:outline-none focus:bg-surface focus:border-ink/30 disabled:opacity-50"
                  />
                  <button
                    type="button"
                    onClick={handleSend}
                    disabled={conv.opted_out || busy || !draft.trim()}
                    className="press h-9 px-3.5 rounded-lg bg-ink text-white text-[12px] font-medium hover:bg-ink/90 disabled:opacity-40 inline-flex items-center gap-1.5"
                  >
                    <Send className="h-3.5 w-3.5" />
                    Send
                  </button>
                </div>
              )}
            </section>

            <div className="lg:col-span-5 space-y-4">
              <section className="panel p-5">
                <h2 className="text-[14px] font-semibold text-ink mb-3">
                  TMS write-backs
                </h2>
                {data.tms_operations.length === 0 ? (
                  <p className="text-[12.5px] text-muted">No write operations recorded.</p>
                ) : (
                  <div className="space-y-2.5">
                    {data.tms_operations.map((op) => (
                      <div
                        key={op.id}
                        className="p-3 rounded-lg border border-line bg-canvas/40 text-[12px]"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium text-ink">
                            {humanizeCode(op.operation_type)}
                          </span>
                          <StatusDot value={op.status} />
                        </div>
                        <div className="flex items-center justify-between gap-2 mt-1">
                          <span className="font-mono text-[10.5px] text-muted truncate">
                            {op.idempotency_key}
                          </span>
                          <CopyIcon value={op.idempotency_key} />
                        </div>
                        <div className="text-[11px] text-muted mt-1 tabular-nums">
                          {op.attempts} {op.attempts === 1 ? "attempt" : "attempts"}
                          {op.reconciled ? ", reconciled" : ""}
                          {op.last_http_status ? `, HTTP ${op.last_http_status}` : ""}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <section className="panel p-5">
                <h2 className="text-[14px] font-semibold text-ink mb-4">
                  Recovery timeline
                </h2>
                <ol className="relative border-l border-line ml-1.5 space-y-4 max-h-[420px] overflow-y-auto pr-1">
                  {data.timeline.map((ev) => (
                    <li key={ev.id} className="pl-4 relative">
                      <span
                        className={`h-2 w-2 rounded-full absolute -left-[4.5px] top-1.5 ring-4 ring-surface ${
                          ev.execution_status === "FAILED"
                            ? "bg-crit"
                            : ev.execution_status === "SKIPPED"
                            ? "bg-subtle"
                            : "bg-ok"
                        }`}
                      />
                      <div className="flex items-center justify-between gap-2 text-[12px]">
                        <span className="font-medium text-ink">
                          {humanizeCode(ev.event_type)}
                        </span>
                        <span className="text-[10.5px] text-muted tabular-nums shrink-0">
                          {new Date(ev.created_at).toLocaleTimeString([], {
                            hour: "2-digit",
                            minute: "2-digit",
                          })}
                        </span>
                      </div>
                      <div className="text-[11px] text-muted mt-0.5">{ev.actor}</div>
                      {ev.metadata && Object.keys(ev.metadata).length > 0 && (
                        <details className="mt-1">
                          <summary className="text-[10.5px] text-muted hover:text-ink cursor-pointer select-none">
                            Details
                          </summary>
                          <pre className="mt-1 p-2 rounded-md bg-canvas text-[10px] font-mono text-ink overflow-x-auto">
                            {JSON.stringify(ev.metadata, null, 2)}
                          </pre>
                        </details>
                      )}
                    </li>
                  ))}
                </ol>
              </section>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
