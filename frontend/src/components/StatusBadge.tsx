const STYLES: Record<string, { bg: string; text: string; dot: string }> = {
  RESOLVED: { bg: "bg-emerald-50", text: "text-emerald-700", dot: "bg-emerald-500" },
  SUCCEEDED: { bg: "bg-emerald-50", text: "text-emerald-700", dot: "bg-emerald-500" },
  NEW_DELIVERY_SLOT: { bg: "bg-emerald-50", text: "text-emerald-700", dot: "bg-emerald-500" },
  ADDRESS_CORRECTED: { bg: "bg-emerald-50", text: "text-emerald-700", dot: "bg-emerald-500" },
  SWITCH_TO_PREPAID: { bg: "bg-emerald-50", text: "text-emerald-700", dot: "bg-emerald-500" },
  OK: { bg: "bg-emerald-50", text: "text-emerald-700", dot: "bg-emerald-500" },
  BOT: { bg: "bg-zinc-100", text: "text-zinc-700", dot: "bg-zinc-400" },
  HUMAN: { bg: "bg-amber-50", text: "text-amber-800", dot: "bg-amber-500" },
  HUMAN_TAKEOVER: { bg: "bg-amber-50", text: "text-amber-800", dot: "bg-amber-500" },
  HUMAN_REVIEW: { bg: "bg-amber-50", text: "text-amber-800", dot: "bg-amber-500" },
  PENDING: { bg: "bg-amber-50", text: "text-amber-700", dot: "bg-amber-500" },
  AMBIGUOUS: { bg: "bg-amber-50", text: "text-amber-800", dot: "bg-amber-500" },
  AWAITING_CONFIRMATION: { bg: "bg-sky-50", text: "text-sky-700", dot: "bg-sky-500" },
  CONTACTED: { bg: "bg-sky-50", text: "text-sky-700", dot: "bg-sky-500" },
  IN_PROGRESS: { bg: "bg-sky-50", text: "text-sky-700", dot: "bg-sky-500" },
  OPEN: { bg: "bg-zinc-100", text: "text-zinc-700", dot: "bg-zinc-400" },
  ESCALATED_OPS: { bg: "bg-rose-50", text: "text-rose-700", dot: "bg-rose-500" },
  RTO_CONFIRMED: { bg: "bg-rose-50", text: "text-rose-700", dot: "bg-rose-500" },
  CLOSED_ABUSE: { bg: "bg-rose-50", text: "text-rose-700", dot: "bg-rose-500" },
  FAILED: { bg: "bg-rose-50", text: "text-rose-700", dot: "bg-rose-500" },
  OPTED_OUT: { bg: "bg-zinc-100", text: "text-zinc-600", dot: "bg-zinc-400" },
  OPT_OUT: { bg: "bg-zinc-100", text: "text-zinc-600", dot: "bg-zinc-400" },
  SKIPPED: { bg: "bg-zinc-100", text: "text-zinc-600", dot: "bg-zinc-400" },
};

const LABELS: Record<string, string> = {
  NEW_DELIVERY_SLOT: "Reattempt",
  ADDRESS_CORRECTED: "Address updated",
  SWITCH_TO_PREPAID: "Prepaid",
  RTO_CONFIRMED: "RTO",
  AWAITING_CONFIRMATION: "Confirming",
  HUMAN_TAKEOVER: "Human takeover",
  ESCALATED_OPS: "Escalated",
  CLOSED_ABUSE: "Closed (abuse)",
  OPTED_OUT: "Opted out",
  OPT_OUT: "Opted out",
  HUMAN_REVIEW: "Human review",
  IN_PROGRESS: "In progress",
  NO_RESPONSE: "No response",
};

function humanize(value: string): string {
  if (LABELS[value]) return LABELS[value];
  const lower = value.replaceAll("_", " ").toLowerCase();
  return lower.charAt(0).toUpperCase() + lower.slice(1);
}

export function StatusBadge({ value }: { value: string | null | undefined }) {
  if (!value) return <span className="text-zinc-300 text-xs">—</span>;
  const st = STYLES[value] || { bg: "bg-zinc-100", text: "text-zinc-700", dot: "bg-zinc-400" };
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2 py-[3px] rounded-full text-[11px] font-medium whitespace-nowrap ${st.bg} ${st.text}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full shrink-0 ${st.dot}`} />
      {humanize(value)}
    </span>
  );
}

export function LangBadge({ value }: { value: string | null | undefined }) {
  const labels: Record<string, string> = {
    en: "EN",
    hi: "HI",
    hinglish: "HI-EN",
    ta: "TA",
  };
  const label = value ? labels[value] || value.toUpperCase() : "—";
  return (
    <span className="inline-flex items-center px-1.5 py-[2px] rounded bg-zinc-100/90 text-zinc-600 text-[10.5px] font-mono font-medium tracking-tight">
      {label}
    </span>
  );
}
