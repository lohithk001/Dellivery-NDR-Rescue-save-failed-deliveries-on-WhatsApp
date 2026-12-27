"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import {
  ArrowLeft,
  Bell,
  Bot,
  MessageSquare,
  Send,
  ShieldAlert,
  UserCheck,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { LangBadge, StatusBadge } from "@/components/StatusBadge";
import { api, ShipmentDetailResponse } from "@/lib/api";

export default function ShipmentDetailPage() {
  const params = useParams<{ awb: string }>();
  const awb = decodeURIComponent(params.awb || "");
  const [data, setData] = useState<ShipmentDetailResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [opName, setOpName] = useState("Fatima (NDR Desk)");
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);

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
    <AppShell>
      <div className="mb-4 flex items-center justify-between">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-xs text-slate-600 hover:text-slate-900"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Ops Queue
        </Link>
        {conv && (
          <Link
            href={`/chat/${conv.id}`}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-700 hover:text-slate-900"
          >
            <MessageSquare className="h-3.5 w-3.5" />
            Open Customer Chat View
          </Link>
        )}
      </div>

      {error && (
        <div className="mb-4 px-3.5 py-2 rounded-md bg-rose-50 border border-rose-200 text-rose-800 text-xs">
          {error}
        </div>
      )}

      {!s ? (
        <div className="text-sm text-slate-500">Loading shipment details...</div>
      ) : (
        <div className="space-y-5">
          {/* Header summary */}
          <div className="bg-white border border-slate-200 rounded-lg p-5">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex items-center gap-2.5">
                  <h1 className="text-lg font-mono font-semibold text-slate-900">
                    {s.awb}
                  </h1>
                  <StatusBadge value={s.status} />
                  <StatusBadge value={s.outcome} />
                  <LangBadge value={s.language} />
                </div>
                <div className="text-xs text-slate-500 mt-1">
                  {s.brand} · NDR {s.ndr_id} · Attempt #{s.attempt_no} ·{" "}
                  {s.reason_code.replaceAll("_", " ")}
                  {s.courier_remark ? ` (${s.courier_remark})` : ""}
                </div>
              </div>
              <div className="text-right">
                <div className="text-sm font-semibold tabular-nums text-slate-900">
                  {s.payment_mode} · ₹{s.cod_amount}
                </div>
                <div className="text-[11px] font-mono text-slate-500 mt-0.5">
                  {s.customer_name} · {s.customer_phone_masked}
                </div>
              </div>
            </div>
            <div className="mt-4 pt-3 border-t border-slate-100 grid grid-cols-1 md:grid-cols-3 gap-3 text-xs text-slate-600">
              <div>
                <span className="text-slate-400">Address:</span>{" "}
                {s.address_line1}
                {s.address_landmark ? `, near ${s.address_landmark}` : ""},{" "}
                {s.city} - {s.pincode}
              </div>
              <div>
                <span className="text-slate-400">Items:</span>{" "}
                {(s.items || []).map((it) => `${it.name} (x${it.qty ?? 1})`).join(", ") || "—"}
              </div>
              <div>
                <span className="text-slate-400">Reminders sent:</span>{" "}
                <span className="tabular-nums font-medium">{conv?.reminder_count ?? 0}/1</span>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-5 gap-5">
            {/* Conversation + Human Takeover */}
            <div className="lg:col-span-3 bg-white border border-slate-200 rounded-lg flex flex-col">
              <div className="px-4 py-3 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-semibold text-slate-900">
                    Conversation
                  </span>
                  {conv && <StatusBadge value={conv.owner} />}
                </div>
                {conv && (
                  <div className="flex items-center gap-2">
                    <input
                      value={opName}
                      onChange={(e) => setOpName(e.target.value)}
                      className="px-2 py-1 text-[11px] border border-slate-200 rounded w-36"
                      aria-label="Operator name"
                    />
                    <button
                      onClick={handleReminder}
                      disabled={busy || conv.opted_out}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-200 text-[11px] font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-40"
                    >
                      <Bell className="h-3 w-3" />
                      Reminder
                    </button>
                    <button
                      onClick={handleTakeover}
                      disabled={busy}
                      className={`inline-flex items-center gap-1 px-2.5 py-1 rounded text-[11px] font-medium ${
                        conv.owner === "HUMAN"
                          ? "bg-amber-600 text-white hover:bg-amber-700"
                          : "bg-slate-900 text-white hover:bg-slate-800"
                      }`}
                    >
                      {conv.owner === "HUMAN" ? (
                        <>
                          <Bot className="h-3 w-3" />
                          Return to Bot
                        </>
                      ) : (
                        <>
                          <UserCheck className="h-3 w-3" />
                          Take Over
                        </>
                      )}
                    </button>
                  </div>
                )}
              </div>

              {conv?.opted_out && (
                <div className="px-4 py-2 bg-zinc-100 border-b border-zinc-200 text-zinc-700 text-xs flex items-center gap-1.5">
                  <ShieldAlert className="h-3.5 w-3.5" />
                  Customer opted out (STOP). Further automated & operator messages are blocked.
                </div>
              )}

              <div className="p-4 space-y-3 flex-1 min-h-[280px] max-h-[460px] overflow-y-auto bg-slate-50/60">
                {!conv ? (
                  <div className="text-xs text-slate-400">No conversation started yet.</div>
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
                          className={`max-w-[82%] rounded-lg px-3.5 py-2 text-xs leading-relaxed border ${
                            isCustomer
                              ? "bg-slate-900 text-white border-slate-900"
                              : isOp
                              ? "bg-amber-50 text-amber-950 border-amber-200"
                              : "bg-white text-slate-800 border-slate-200"
                          }`}
                        >
                          <div className="flex items-center gap-2 mb-1 text-[10px] opacity-70">
                            <span>
                              {isOp ? m.operator_name || "OPERATOR" : m.sender}
                              {m.is_reminder ? " · REMINDER" : ""}
                            </span>
                            <span>
                              {new Date(m.created_at).toLocaleTimeString()}
                            </span>
                          </div>
                          <div>{m.text}</div>
                        </div>
                      </div>
                    );
                  })
                )}
              </div>

              {conv && (
                <div className="p-3 border-t border-slate-200 flex items-center gap-2">
                  <input
                    value={draft}
                    onChange={(e) => setDraft(e.target.value)}
                    disabled={conv.opted_out || busy}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") handleSend();
                    }}
                    placeholder={
                      conv.opted_out
                        ? "Opted out — messaging disabled"
                        : "Send operator reply (auto-takes over from bot)..."
                    }
                    className="flex-1 px-3 py-1.5 text-xs border border-slate-200 rounded-md focus:outline-none focus:ring-1 focus:ring-slate-400 disabled:bg-slate-100"
                  />
                  <button
                    onClick={handleSend}
                    disabled={conv.opted_out || busy || !draft.trim()}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-md bg-slate-900 text-white text-xs font-medium hover:bg-slate-800 disabled:opacity-40"
                  >
                    <Send className="h-3.5 w-3.5" />
                    Send
                  </button>
                </div>
              )}
            </div>

            {/* Right column: TMS Outbox + Event Timeline */}
            <div className="lg:col-span-2 space-y-5">
              <div className="bg-white border border-slate-200 rounded-lg p-4">
                <h2 className="text-sm font-semibold text-slate-900 mb-3">
                  TMS Write-Back Operations
                </h2>
                {data.tms_operations.length === 0 ? (
                  <div className="text-xs text-slate-400">No TMS write operations recorded.</div>
                ) : (
                  <div className="space-y-2.5">
                    {data.tms_operations.map((op) => (
                      <div
                        key={op.id}
                        className="p-2.5 rounded border border-slate-200 bg-slate-50 text-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium text-slate-900">
                            {op.operation_type}
                          </span>
                          <div className="flex items-center gap-1">
                            {op.reconciled && (
                              <span className="px-1.5 py-0.5 rounded bg-sky-50 text-sky-700 text-[10px] font-medium ring-1 ring-inset ring-sky-200">
                                RECONCILED
                              </span>
                            )}
                            <StatusBadge value={op.status} />
                          </div>
                        </div>
                        <div className="font-mono text-[10px] text-slate-500 mt-1 truncate">
                          {op.idempotency_key}
                        </div>
                        <div className="text-[11px] text-slate-500 mt-1">
                          Attempts: {op.attempts}
                          {op.last_http_status ? ` · HTTP ${op.last_http_status}` : ""}
                          {op.last_error ? ` · ${op.last_error}` : ""}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="bg-white border border-slate-200 rounded-lg p-4">
                <h2 className="text-sm font-semibold text-slate-900 mb-3">
                  Audit Timeline ({data.timeline.length})
                </h2>
                <div className="space-y-3 max-h-[360px] overflow-y-auto pr-1">
                  {data.timeline.map((ev) => (
                    <div
                      key={ev.id}
                      className="border-l-2 border-slate-200 pl-3 py-0.5 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-slate-900">
                          {ev.event_type}
                        </span>
                        <StatusBadge value={ev.execution_status} />
                      </div>
                      <div className="text-[11px] text-slate-500 mt-0.5">
                        {ev.actor} · {new Date(ev.created_at).toLocaleString()}
                      </div>
                      {ev.metadata && Object.keys(ev.metadata).length > 0 && (
                        <pre className="mt-1 p-1.5 rounded bg-slate-50 text-[10px] font-mono text-slate-600 overflow-x-auto">
                          {JSON.stringify(ev.metadata)}
                        </pre>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
