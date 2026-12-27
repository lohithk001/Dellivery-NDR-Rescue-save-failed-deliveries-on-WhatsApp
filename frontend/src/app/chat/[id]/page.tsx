"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, Send } from "lucide-react";
import { LangTag, StatusDot, humanizeCode } from "@/components/StatusBadge";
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
    <div className="min-h-screen bg-canvas flex items-center justify-center p-0 sm:p-6">
      <div className="w-full sm:max-w-[430px] h-screen sm:h-[740px] bg-surface sm:rounded-2xl sm:border sm:border-line flex flex-col overflow-hidden">
        <header className="px-4 py-3 bg-surface border-b border-line flex items-center justify-between gap-2 shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <Link
              href="/ndr"
              aria-label="Back"
              className="press h-9 w-9 -ml-1.5 rounded-lg text-subtle hover:text-ink hover:bg-canvas inline-flex items-center justify-center"
            >
              <ArrowLeft className="h-4 w-4" />
            </Link>
            <div className="h-8 w-8 rounded-full bg-accent-soft text-accent flex items-center justify-center text-[13px] font-semibold shrink-0">
              {(meta?.brand || "D").slice(0, 1).toUpperCase()}
            </div>
            <div className="min-w-0">
              <div className="text-[13.5px] font-semibold text-ink truncate leading-tight">
                {meta?.brand || "Dellivery"}
              </div>
              <div className="text-[11px] font-mono text-muted truncate mt-0.5">
                {meta?.awb || "Loading"}
              </div>
            </div>
          </div>
          {meta && <LangTag value={meta.language} />}
        </header>

        {meta && (
          <div className="px-4 py-2 bg-canvas/60 border-b border-line flex items-center justify-between text-[11.5px]">
            <span className="text-muted">{humanizeCode(meta.state)}</span>
            <StatusDot value={meta.outcome || meta.owner} />
          </div>
        )}

        <div className="flex-1 overflow-y-auto px-4 py-4 space-y-2.5 bg-canvas/40">
          {error && (
            <div className="bg-crit-soft text-crit text-[12px] rounded-lg p-3">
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
                  className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-[13px] leading-[1.45] border ${
                    isCustomer
                      ? "bg-accent-soft border-accent/20 text-ink rounded-br-sm"
                      : "bg-surface border-line text-ink rounded-bl-sm"
                  }`}
                >
                  {m.sender === "OPERATOR" && (
                    <div className="text-[10.5px] font-medium text-warn mb-0.5">
                      {m.operator_name || "Operations"}
                    </div>
                  )}
                  {m.is_reminder && (
                    <div className="text-[10.5px] font-medium text-accent mb-0.5">
                      Reminder
                    </div>
                  )}
                  <div className="whitespace-pre-wrap">{m.text}</div>
                  <div className="text-[10px] text-muted text-right mt-1 tabular-nums">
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
            <div className="flex justify-start">
              <div className="bg-surface border border-line rounded-2xl rounded-bl-sm px-3.5 py-3 flex items-center gap-1">
                <span className="h-1.5 w-1.5 rounded-full bg-subtle animate-[typing-dot_1.2s_infinite]" />
                <span className="h-1.5 w-1.5 rounded-full bg-subtle animate-[typing-dot_1.2s_0.15s_infinite]" />
                <span className="h-1.5 w-1.5 rounded-full bg-subtle animate-[typing-dot_1.2s_0.3s_infinite]" />
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        <footer className="p-3 bg-surface border-t border-line flex items-center gap-2 shrink-0">
          <input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") handleSend();
            }}
            placeholder={meta?.opted_out ? "Opted out" : "Write a reply"}
            className="flex-1 h-9 px-3.5 rounded-full bg-canvas border border-line text-[13px] placeholder:text-subtle focus:outline-none focus:bg-surface focus:border-ink/30"
          />
          <button
            type="button"
            onClick={handleSend}
            disabled={sending || !draft.trim()}
            aria-label="Send message"
            className="press h-10 w-10 rounded-full bg-accent text-white flex items-center justify-center hover:bg-accent-hover disabled:opacity-40 shrink-0"
          >
            <Send className="h-4 w-4" />
          </button>
        </footer>
      </div>
    </div>
  );
}
