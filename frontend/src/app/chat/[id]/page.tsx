"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, BadgeCheck, Send } from "lucide-react";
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
  }, [messages.length, sending]);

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
    <div className="min-h-screen bg-[#F4F4F5] flex items-center justify-center p-0 sm:p-6">
      <div className="w-full sm:max-w-[430px] h-screen sm:h-[760px] bg-white sm:rounded-[20px] sm:border sm:border-zinc-200/90 sm:shadow-[0_12px_36px_rgba(0,0,0,0.06)] flex flex-col overflow-hidden animate-fade-rise">
        {/* Header */}
        <header className="px-4 py-3 bg-[#0E4F3A] text-white flex items-center justify-between gap-2 shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <Link
              href="/"
              className="p-1.5 -ml-1.5 rounded-full hover:bg-white/10 transition-colors"
              aria-label="Back to Queue"
            >
              <ArrowLeft className="h-4 w-4" />
            </Link>
            <div className="h-8 w-8 rounded-full bg-white/15 flex items-center justify-center text-[13px] font-semibold shrink-0">
              {(meta?.brand || "D").slice(0, 1).toUpperCase()}
            </div>
            <div className="min-w-0">
              <div className="text-[13.5px] font-semibold flex items-center gap-1 truncate leading-tight">
                {meta?.brand || "Dellivery"}
                <BadgeCheck className="h-3.5 w-3.5 text-emerald-300 shrink-0" />
              </div>
              <div className="text-[11px] text-emerald-100/90 font-mono truncate mt-0.5">
                {meta?.awb || "Loading…"} {meta ? `· ₹${meta.cod_amount} COD` : ""}
              </div>
            </div>
          </div>
          {meta && (
            <span className="px-1.5 py-0.5 rounded bg-white/15 text-[10px] font-mono text-white">
              {meta.language === "hinglish" ? "HI-EN" : meta.language.toUpperCase()}
            </span>
          )}
        </header>

        {/* Status strip */}
        {meta && (
          <div className="px-4 py-2 bg-white border-b border-zinc-200/80 flex items-center justify-between gap-2 text-[11px] text-zinc-500">
            <span className="truncate">
              {meta.state.replaceAll("_", " ").toLowerCase().replace(/^\w/, (c) => c.toUpperCase())}
            </span>
            <div className="flex items-center gap-1.5 shrink-0">
              <LangBadge value={meta.language} />
              <StatusBadge value={meta.outcome || meta.owner} />
            </div>
          </div>
        )}

        {/* Messages */}
        <div className="flex-1 overflow-y-auto px-3.5 py-4 space-y-2 chat-canvas">
          {error && (
            <div className="bg-rose-50 border border-rose-200 text-rose-800 text-[12px] rounded-lg p-2.5">
              {error}
            </div>
          )}

          {messages.map((m) => {
            const isCustomer = m.sender === "CUSTOMER";
            return (
              <div
                key={m.id}
                className={`flex animate-bubble-in ${
                  isCustomer ? "justify-end" : "justify-start"
                }`}
              >
                <div
                  className={`max-w-[85%] rounded-2xl px-3.5 py-2 text-[13px] leading-[1.42] border ${
                    isCustomer
                      ? "bg-[#E2F7E3] border-[#CBEACA] text-zinc-900 rounded-br-sm"
                      : "bg-white border-zinc-200/70 text-zinc-900 rounded-bl-sm shadow-[0_1px_1px_rgba(0,0,0,0.03)]"
                  }`}
                >
                  {m.sender === "OPERATOR" && (
                    <div className="text-[10.5px] font-semibold text-amber-700 mb-0.5">
                      {m.operator_name || "Ops specialist"}
                    </div>
                  )}
                  {m.is_reminder && (
                    <div className="text-[10.5px] font-semibold text-emerald-700 mb-0.5">
                      Reminder
                    </div>
                  )}
                  <div className="whitespace-pre-wrap">{m.text}</div>
                  <div className="text-[10px] text-zinc-400 text-right mt-1 tabular-nums">
                    {new Date(m.created_at).toLocaleTimeString([], {
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </div>
                </div>
              </div>
            );
          })}

          {sending && (
            <div className="flex justify-start animate-bubble-in">
              <div className="bg-white border border-zinc-200/70 rounded-2xl rounded-bl-sm px-3.5 py-3 flex items-center gap-1">
                <span className="h-1.5 w-1.5 rounded-full bg-zinc-400 animate-[typing-dot_1.2s_infinite]" />
                <span className="h-1.5 w-1.5 rounded-full bg-zinc-400 animate-[typing-dot_1.2s_0.15s_infinite]" />
                <span className="h-1.5 w-1.5 rounded-full bg-zinc-400 animate-[typing-dot_1.2s_0.3s_infinite]" />
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        {/* Input */}
        <footer className="p-2.5 bg-white border-t border-zinc-200/80 flex items-center gap-2 shrink-0">
          <input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") handleSend();
            }}
            placeholder={
              meta?.opted_out
                ? "Opted out — send to verify silence"
                : "Message in EN, Hindi, Hinglish, or Tamil…"
            }
            className="flex-1 px-4 py-2 rounded-full bg-zinc-100/90 border border-transparent text-[13px] placeholder:text-zinc-400 focus:outline-none focus:bg-white focus:border-zinc-300 transition-all"
          />
          <button
            onClick={handleSend}
            disabled={sending || !draft.trim()}
            className="btn-press h-9 w-9 rounded-full bg-[#0E4F3A] text-white flex items-center justify-center hover:bg-[#0B3F2E] disabled:opacity-40 shrink-0"
            aria-label="Send message"
          >
            <Send className="h-4 w-4" />
          </button>
        </footer>
      </div>
    </div>
  );
}
