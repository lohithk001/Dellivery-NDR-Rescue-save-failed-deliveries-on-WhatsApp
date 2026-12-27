"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, Send, ShieldCheck } from "lucide-react";
import { LangBadge, StatusBadge } from "@/components/StatusBadge";
import { api, ChatMessage } from "@/lib/api";

export default function CustomerChatPage() {
  const params = useParams<{ id: string }>();
  const id = params.id || "";
  const [meta, setMeta] = useState<{
    awb: string;
    brand: string;
    reason_code: string;
    cod_amount: number;
    language: string;
    state: string;
    owner: string;
    outcome: string | null;
    opted_out: boolean;
  } | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  const load = useCallback(async () => {
    try {
      const res = await api.getChat(id);
      setMeta({
        awb: res.awb,
        brand: res.brand,
        reason_code: res.reason_code,
        cod_amount: res.cod_amount,
        language: res.language,
        state: res.state,
        owner: res.owner,
        outcome: res.outcome,
        opted_out: res.opted_out,
      });
      setMessages(res.messages);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Conversation not found");
    }
  }, [id]);

  useEffect(() => {
    if (id) load();
  }, [id, load]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleSend = async () => {
    if (!draft.trim() || sending) return;
    const text = draft.trim();
    setDraft("");
    setSending(true);
    try {
      const res = await api.sendChatMessage(id, text);
      setMessages(res.messages);
      setMeta((prev) =>
        prev
          ? {
              ...prev,
              language: res.language,
              state: res.state,
              owner: res.owner,
              outcome: res.outcome,
              opted_out: res.opted_out,
            }
          : prev
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send message");
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-100 flex flex-col items-center justify-center p-0 sm:p-4">
      <div className="w-full sm:max-w-md h-screen sm:h-[760px] bg-white sm:rounded-2xl sm:border sm:border-slate-200 sm:shadow-sm flex flex-col overflow-hidden">
        {/* WhatsApp-style header */}
        <header className="px-4 py-3 bg-emerald-800 text-white flex items-center justify-between gap-2 shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <Link
              href="/"
              className="p-1 -ml-1 rounded hover:bg-emerald-700"
              aria-label="Back to Ops Console"
            >
              <ArrowLeft className="h-4 w-4" />
            </Link>
            <div className="min-w-0">
              <div className="text-sm font-semibold flex items-center gap-1 truncate">
                {meta?.brand || "Dellivery"} Delivery Care
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-300 shrink-0" />
              </div>
              <div className="text-[11px] text-emerald-100 font-mono truncate">
                AWB: {meta?.awb || "—"} {meta ? `· ₹${meta.cod_amount}` : ""}
              </div>
            </div>
          </div>
          {meta && <LangBadge value={meta.language} />}
        </header>

        {/* Subtle status strip */}
        {meta && (
          <div className="px-4 py-1.5 bg-emerald-50 border-b border-emerald-100 flex items-center justify-between text-[11px] text-emerald-900">
            <span>State: {meta.state.replaceAll("_", " ")}</span>
            <StatusBadge value={meta.outcome || meta.owner} />
          </div>
        )}

        {/* Message thread */}
        <div
          className="flex-1 overflow-y-auto px-3.5 py-4 space-y-2.5"
          style={{ backgroundColor: "#ECE5DD" }}
        >
          {error && (
            <div className="bg-rose-50 border border-rose-200 text-rose-800 text-xs rounded-lg p-2.5">
              {error}
            </div>
          )}
          {messages.map((m) => {
            const isCustomer = m.sender === "CUSTOMER";
            return (
              <div
                key={m.id}
                className={`flex ${isCustomer ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={`max-w-[85%] rounded-lg px-3 py-2 text-[13px] leading-snug shadow-sm ${
                    isCustomer
                      ? "bg-[#D9FDD3] text-slate-900 rounded-tr-none"
                      : "bg-white text-slate-900 rounded-tl-none"
                  }`}
                >
                  {m.sender === "OPERATOR" && (
                    <div className="text-[10px] font-semibold text-amber-700 mb-0.5">
                      {m.operator_name || "Ops Specialist"}
                    </div>
                  )}
                  {m.is_reminder && (
                    <div className="text-[10px] font-semibold text-emerald-700 mb-0.5">
                      Reminder
                    </div>
                  )}
                  <div className="whitespace-pre-wrap">{m.text}</div>
                  <div className="text-[10px] text-slate-500 text-right mt-1">
                    {new Date(m.created_at).toLocaleTimeString([], {
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </div>
                </div>
              </div>
            );
          })}
          <div ref={bottomRef} />
        </div>

        {/* Input bar */}
        <footer className="p-2.5 bg-slate-100 border-t border-slate-200 flex items-center gap-2 shrink-0">
          <input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") handleSend();
            }}
            placeholder={
              meta?.opted_out
                ? "Opted out — type to verify silence"
                : "Type a message (English, Hindi, Hinglish, Tamil)..."
            }
            className="flex-1 px-3.5 py-2 rounded-full bg-white border border-slate-200 text-sm focus:outline-none focus:ring-1 focus:ring-emerald-600"
          />
          <button
            onClick={handleSend}
            disabled={sending || !draft.trim()}
            className="h-9 w-9 rounded-full bg-emerald-700 text-white flex items-center justify-center hover:bg-emerald-800 disabled:opacity-40 shrink-0"
            aria-label="Send message"
          >
            <Send className="h-4 w-4" />
          </button>
        </footer>
      </div>
    </div>
  );
}
