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
  ShieldAlert,
  UserCheck,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { LangBadge, StatusBadge } from "@/components/StatusBadge";
import { api, ShipmentDetailResponse } from "@/lib/api";

function CopyButton({ value, label }: { value: string; label?: string }) {
  const [copied, setCopied] = useState(false);
  const handleCopy = () => {
    navigator.clipboard?.writeText(value).catch(() => {});
    setCopied(true);
    setTimeout(() => setCopied(false), 1400);
  };
  return (
    <button
      type="button"
      onClick={handleCopy}
      title={label || "Copy"}
      className="inline-flex items-center gap-1 text-zinc-400 hover:text-zinc-700 transition-colors p-0.5"
    >
      {copied ? (
        <Check className="h-3.5 w-3.5 text-emerald-600" />
      ) : (
        <Copy className="h-3.5 w-3.5" />
      )}
    </button>
  );
}

export default function ShipmentDetailPage() {
  const params = useParams<{ awb: string }>();
  const awb = decodeURIComponent(params.awb || "");
  const [data, setData] = useState<ShipmentDetailResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [opName, setOpName] = useState("Fatima");
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  const load = useCallback(async () => {
    try {
      setError(null);
      const res = await api.getShipmentDetail(awb);
      setData(res);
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

  const handleTakeover = async () => {
    if (!data?.conversation) return;
    setBusy(true);
    try {
      if (data.conversation.owner === "HUMAN") {
        await api.release(data.conversation.id, opName);
      } else {
        await api.takeover(data.conversation.id, opName);
      }
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to change owner");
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
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send reminder");
    } finally {
      setBusy(false);
    }
  };

  const conv = data?.conversation;
  const s = data?.shipment;

  return (
    <AppShell>
      {/* Top breadcrumb */}
      <div className="mb-5 flex items-center justify-between gap-2">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-[12.5px] font-medium text-zinc-500 hover:text-zinc-900 transition-colors"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Queue
        </Link>
        {conv && (
          <Link
            href={`/chat/${conv.id}`}
            className="btn-press inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-white border border-zinc-200/90 text-[12px] font-medium text-zinc-700 hover:bg-zinc-50"
          >
            <MessageSquare className="h-3.5 w-3.5" />
            Customer chat view
          </Link>
        )}
      </div>

      {error && (
        <div className="mb-4 px-3.5 py-2.5 rounded-lg bg-rose-50 border border-rose-200/80 text-rose-800 text-[12.5px]">
          {error}
        </div>
      )}

      {!s ? (
        <div className="space-y-4">
          <div className="skeleton h-28 w-full rounded-lg" />
          <div className="grid grid-cols-1 lg:grid-cols-5 gap-5">
            <div className="lg:col-span-3 skeleton h-96 rounded-lg" />
            <div className="lg:col-span-2 skeleton h-96 rounded-lg" />
          </div>
        </div>
      ) : (
        <div className="space-y-5">
          {/* Header summary */}
          <div className="bg-white border border-zinc-200/80 rounded-lg shadow-subtle p-5">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="text-[19px] font-mono font-semibold tracking-tight text-zinc-900">
                    {s.awb}
                  </h1>
                  <CopyButton value={s.awb} label="Copy AWB" />
                  <StatusBadge value={s.status} />
                  <StatusBadge value={s.outcome} />
                  <LangBadge value={s.language} />
                </div>
                <p className="text-[12.5px] text-zinc-500 mt-1.5">
                  {s.brand} · {s.reason_code.replaceAll("_", " ").toLowerCase()}
                  {s.courier_remark ? ` — ${s.courier_remark}` : ""} · Attempt {s.attempt_no}
                </p>
              </div>
              <div className="text-left sm:text-right">
                <div className="text-[15px] font-semibold tabular-nums text-zinc-900">
                  {s.payment_mode} · ₹{s.cod_amount}
                </div>
                <div className="text-[11.5px] font-mono text-zinc-500 mt-0.5">
                  {s.customer_name} · {s.customer_phone_masked}
                </div>
              </div>
            </div>

            <dl className="mt-4 pt-4 border-t border-zinc-100 grid grid-cols-1 md:grid-cols-3 gap-4 text-[12px]">
              <div>
                <dt className="text-[11px] text-zinc-400 mb-0.5">Delivery address</dt>
                <dd className="text-zinc-700 leading-relaxed">
                  {s.address_line1}
                  {s.address_landmark ? `, near ${s.address_landmark}` : ""}, {s.city} - {s.pincode}
                </dd>
              </div>
              <div>
                <dt className="text-[11px] text-zinc-400 mb-0.5">Items</dt>
                <dd className="text-zinc-700">
                  {(s.items || []).map((it) => `${it.name} × ${it.qty ?? 1}`).join(", ") || "—"}
                </dd>
              </div>
              <div>
                <dt className="text-[11px] text-zinc-400 mb-0.5">Follow-ups</dt>
                <dd className="text-zinc-700 tabular-nums">
                  {conv?.reminder_count ?? 0} of 1 reminder sent · NDR{" "}
                  <span className="font-mono text-[11px] text-zinc-500">{s.ndr_id}</span>
                </dd>
              </div>
            </dl>
          </div>

          {/* Two-pane workspace */}
          <div className="grid grid-cols-1 lg:grid-cols-5 gap-5 items-start">
            {/* Conversation + takeover */}
            <section className="lg:col-span-3 bg-white border border-zinc-200/80 rounded-lg shadow-subtle flex flex-col overflow-hidden">
              <div className="px-4 py-3 border-b border-zinc-200/70 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <h2 className="text-[13.5px] font-semibold text-zinc-900">
                    Conversation
                  </h2>
                  {conv && <StatusBadge value={conv.owner} />}
                </div>
                {conv && (
                  <div className="flex items-center gap-1.5">
                    <input
                      value={opName}
                      onChange={(e) => setOpName(e.target.value)}
                      className="px-2 py-1 text-[11.5px] bg-zinc-50 border border-zinc-200/90 rounded-md w-24 text-zinc-700 focus:outline-none focus:bg-white focus:border-zinc-400 transition-colors"
                      aria-label="Operator name"
                    />
                    <button
                      onClick={handleReminder}
                      disabled={busy || conv.opted_out}
                      className="btn-press inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-zinc-200/90 bg-white text-[11.5px] font-medium text-zinc-700 hover:bg-zinc-50 disabled:opacity-40"
                    >
                      <Bell className="h-3 w-3" />
                      Remind
                    </button>
                    <button
                      onClick={handleTakeover}
                      disabled={busy}
                      className={`btn-press inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11.5px] font-medium disabled:opacity-50 ${
                        conv.owner === "HUMAN"
                          ? "bg-amber-600 text-white hover:bg-amber-700"
                          : "bg-zinc-900 text-white hover:bg-zinc-800"
                      }`}
                    >
                      {conv.owner === "HUMAN" ? (
                        <>
                          <Bot className="h-3 w-3" />
                          Return to bot
                        </>
                      ) : (
                        <>
                          <UserCheck className="h-3 w-3" />
                          Take over
                        </>
                      )}
                    </button>
                  </div>
                )}
              </div>

              {conv?.opted_out && (
                <div className="px-4 py-2 bg-zinc-100 border-b border-zinc-200 text-zinc-700 text-[12px] flex items-center gap-2">
                  <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
                  Opted out via STOP. Automated and operator messages are suppressed.
                </div>
              )}

              <div className="p-4 space-y-3 min-h-[300px] max-h-[500px] overflow-y-auto bg-[#FAFAFA]">
                {!conv ? (
                  <div className="text-[12.5px] text-zinc-400 text-center py-12">
                    No conversation started yet.
                  </div>
                ) : (
                  conv.messages.map((m) => {
                    const isCustomer = m.sender === "CUSTOMER";
                    const isOp = m.sender === "OPERATOR";
                    return (
                      <div
                        key={m.id}
                        className={`flex animate-bubble-in ${
                          isCustomer ? "justify-end" : "justify-start"
                        }`}
                      >
                        <div
                          className={`max-w-[82%] rounded-xl px-3.5 py-2.5 text-[12.5px] leading-relaxed border ${
                            isCustomer
                              ? "bg-zinc-900 text-white border-zinc-900 rounded-br-sm"
                              : isOp
                              ? "bg-amber-50 text-amber-950 border-amber-200/90 rounded-bl-sm"
                              : "bg-white text-zinc-800 border-zinc-200/80 shadow-[0_1px_1px_rgba(0,0,0,0.02)] rounded-bl-sm"
                          }`}
                        >
                          <div className="flex items-center gap-2 mb-1 text-[10px] opacity-65">
                            <span className="font-medium">
                              {isOp ? m.operator_name || "Operator" : isCustomer ? "Customer" : "Agent"}
                              {m.is_reminder ? " · Reminder" : ""}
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
                <div className="p-3 bg-white border-t border-zinc-200/70 flex items-center gap-2">
                  <input
                    value={draft}
                    onChange={(e) => setDraft(e.target.value)}
                    disabled={conv.opted_out || busy}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") handleSend();
                    }}
                    placeholder={
                      conv.opted_out
                        ? "Opted out — messaging blocked"
                        : "Reply as operator (pauses automation)…"
                    }
                    className="flex-1 px-3 py-2 text-[12.5px] bg-zinc-50 border border-zinc-200/90 rounded-md focus:outline-none focus:bg-white focus:border-zinc-400 focus:ring-2 focus:ring-zinc-900/5 disabled:opacity-60 transition-all"
                  />
                  <button
                    onClick={handleSend}
                    disabled={conv.opted_out || busy || !draft.trim()}
                    className="btn-press inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md bg-zinc-900 text-white text-[12px] font-medium hover:bg-zinc-800 disabled:opacity-40"
                  >
                    <Send className="h-3.5 w-3.5" />
                    Send
                  </button>
                </div>
              )}
            </section>

            {/* Outbox + Audit timeline */}
            <div className="lg:col-span-2 space-y-5">
              <section className="bg-white border border-zinc-200/80 rounded-lg shadow-subtle p-4">
                <h2 className="text-[13.5px] font-semibold text-zinc-900 mb-3">
                  TMS Write-Back Outbox
                </h2>
                {data.tms_operations.length === 0 ? (
                  <p className="text-[12px] text-zinc-400">No write operations yet.</p>
                ) : (
                  <div className="space-y-2">
                    {data.tms_operations.map((op) => (
                      <div
                        key={op.id}
                        className="p-3 rounded-md border border-zinc-200/70 bg-zinc-50/70 text-[12px]"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium text-zinc-900">
                            {op.operation_type.replaceAll("_", " ")}
                          </span>
                          <div className="flex items-center gap-1">
                            {op.reconciled && (
                              <span className="px-1.5 py-0.5 rounded-full bg-sky-50 text-sky-700 text-[10px] font-medium">
                                Reconciled
                              </span>
                            )}
                            <StatusBadge value={op.status} />
                          </div>
                        </div>
                        <div className="flex items-center justify-between gap-2 mt-1.5">
                          <span className="font-mono text-[10.5px] text-zinc-500 truncate">
                            {op.idempotency_key}
                          </span>
                          <CopyButton value={op.idempotency_key} label="Copy Idempotency-Key" />
                        </div>
                        <div className="text-[11px] text-zinc-500 mt-1 tabular-nums">
                          {op.attempts} {op.attempts === 1 ? "attempt" : "attempts"}
                          {op.last_http_status ? ` · HTTP ${op.last_http_status}` : ""}
                          {op.last_error ? ` · ${op.last_error}` : ""}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <section className="bg-white border border-zinc-200/80 rounded-lg shadow-subtle p-4">
                <div className="flex items-center justify-between mb-3">
                  <h2 className="text-[13.5px] font-semibold text-zinc-900">
                    Timeline
                  </h2>
                  <span className="text-[11px] text-zinc-400 tabular-nums">
                    {data.timeline.length} events
                  </span>
                </div>
                <ol className="relative border-l border-zinc-200 ml-1.5 space-y-3.5 max-h-[420px] overflow-y-auto pr-1">
                  {data.timeline.map((ev) => (
                    <li key={ev.id} className="pl-4 relative">
                      <span
                        className={`h-2 w-2 rounded-full absolute -left-[4.5px] top-1.5 ring-4 ring-white ${
                          ev.execution_status === "FAILED"
                            ? "bg-rose-500"
                            : ev.execution_status === "SKIPPED"
                            ? "bg-zinc-400"
                            : "bg-emerald-500"
                        }`}
                      />
                      <div className="flex items-center justify-between gap-2 text-[12px]">
                        <span className="font-medium text-zinc-900">
                          {ev.event_type.replaceAll("_", " ")}
                        </span>
                        <span className="text-[10.5px] text-zinc-400 tabular-nums shrink-0">
                          {new Date(ev.created_at).toLocaleTimeString([], {
                            hour: "2-digit",
                            minute: "2-digit",
                          })}
                        </span>
                      </div>
                      <div className="text-[11px] text-zinc-500 mt-0.5">
                        {ev.actor} · {new Date(ev.created_at).toLocaleDateString()}
                      </div>
                      {ev.metadata && Object.keys(ev.metadata).length > 0 && (
                        <details className="mt-1">
                          <summary className="text-[10.5px] text-zinc-400 hover:text-zinc-700 cursor-pointer select-none">
                            Metadata
                          </summary>
                          <pre className="mt-1 p-2 rounded bg-zinc-50 border border-zinc-100 text-[10px] font-mono text-zinc-600 overflow-x-auto">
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
