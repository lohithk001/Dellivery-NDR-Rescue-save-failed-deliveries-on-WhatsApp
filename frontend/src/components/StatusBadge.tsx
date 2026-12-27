const DOT_MAP: Record<string, { dot: string; text: string }> = {
  RESOLVED: { dot: "bg-ok", text: "text-ok" },
  SUCCEEDED: { dot: "bg-ok", text: "text-ok" },
  NEW_DELIVERY_SLOT: { dot: "bg-ok", text: "text-ok" },
  ADDRESS_CORRECTED: { dot: "bg-ok", text: "text-ok" },
  SWITCH_TO_PREPAID: { dot: "bg-ok", text: "text-ok" },
  OK: { dot: "bg-ok", text: "text-ok" },
  AWAITING_CONFIRMATION: { dot: "bg-accent", text: "text-ink" },
  CONTACTED: { dot: "bg-accent", text: "text-ink" },
  IN_PROGRESS: { dot: "bg-accent", text: "text-ink" },
  HUMAN: { dot: "bg-warn", text: "text-warn" },
  HUMAN_TAKEOVER: { dot: "bg-warn", text: "text-warn" },
  HUMAN_REVIEW: { dot: "bg-warn", text: "text-warn" },
  PENDING: { dot: "bg-warn", text: "text-warn" },
  AMBIGUOUS: { dot: "bg-warn", text: "text-warn" },
  ESCALATED_OPS: { dot: "bg-crit", text: "text-crit" },
  RTO_CONFIRMED: { dot: "bg-crit", text: "text-crit" },
  CLOSED_ABUSE: { dot: "bg-crit", text: "text-crit" },
  FAILED: { dot: "bg-crit", text: "text-crit" },
  OPTED_OUT: { dot: "bg-subtle", text: "text-muted" },
  OPT_OUT: { dot: "bg-subtle", text: "text-muted" },
  BOT: { dot: "bg-subtle", text: "text-muted" },
  OPEN: { dot: "bg-warn", text: "text-ink" },
  SKIPPED: { dot: "bg-subtle", text: "text-muted" },
};

const LABELS: Record<string, string> = {
  NEW_DELIVERY_SLOT: "Rescheduled",
  ADDRESS_CORRECTED: "Address updated",
  SWITCH_TO_PREPAID: "Prepaid",
  RTO_CONFIRMED: "RTO",
  AWAITING_CONFIRMATION: "Confirming",
  HUMAN_TAKEOVER: "Human takeover",
  ESCALATED_OPS: "Escalated",
  CLOSED_ABUSE: "Closed",
  OPTED_OUT: "Opted out",
  OPT_OUT: "Opted out",
  HUMAN_REVIEW: "Review needed",
  IN_PROGRESS: "In progress",
  NO_RESPONSE: "No response",
};

export function humanizeCode(value: string | null | undefined): string {
  if (!value) return "—";
  if (LABELS[value]) return LABELS[value];
  const s = value.replaceAll("_", " ").toLowerCase();
  return s.charAt(0).toUpperCase() + s.slice(1);
}

export function StatusDot({ value }: { value: string | null | undefined }) {
  if (!value) return <span className="text-muted text-[12px]">—</span>;
  const st = DOT_MAP[value] || { dot: "bg-subtle", text: "text-muted" };
  return (
    <span className={`inline-flex items-center gap-1.5 text-[12px] font-medium whitespace-nowrap ${st.text}`}>
      <span className={`h-1.5 w-1.5 rounded-full shrink-0 ${st.dot}`} />
      {humanizeCode(value)}
    </span>
  );
}

export function LangTag({ value }: { value: string | null | undefined }) {
  const map: Record<string, string> = {
    en: "English",
    hi: "Hindi",
    hinglish: "Hinglish",
    ta: "Tamil",
  };
  return (
    <span className="text-[11.5px] text-muted">
      {value ? map[value] || value.toUpperCase() : "—"}
    </span>
  );
}
