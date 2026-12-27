const STYLES: Record<string, string> = {
  RESOLVED: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  SUCCEEDED: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  NEW_DELIVERY_SLOT: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  ADDRESS_CORRECTED: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  SWITCH_TO_PREPAID: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  OK: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  BOT: "bg-slate-100 text-slate-700 ring-slate-200",
  HUMAN: "bg-amber-50 text-amber-800 ring-amber-200",
  HUMAN_TAKEOVER: "bg-amber-50 text-amber-800 ring-amber-200",
  AWAITING_CONFIRMATION: "bg-sky-50 text-sky-700 ring-sky-200",
  CONTACTED: "bg-sky-50 text-sky-700 ring-sky-200",
  IN_PROGRESS: "bg-sky-50 text-sky-700 ring-sky-200",
  PENDING: "bg-amber-50 text-amber-700 ring-amber-200",
  AMBIGUOUS: "bg-amber-50 text-amber-800 ring-amber-300",
  ESCALATED_OPS: "bg-rose-50 text-rose-700 ring-rose-200",
  RTO_CONFIRMED: "bg-rose-50 text-rose-700 ring-rose-200",
  CLOSED_ABUSE: "bg-rose-50 text-rose-700 ring-rose-200",
  FAILED: "bg-rose-50 text-rose-700 ring-rose-200",
  OPTED_OUT: "bg-zinc-100 text-zinc-700 ring-zinc-300",
  OPT_OUT: "bg-zinc-100 text-zinc-700 ring-zinc-300",
};

export function StatusBadge({ value }: { value: string | null | undefined }) {
  if (!value) return <span className="text-slate-400 text-xs">—</span>;
  const cls = STYLES[value] || "bg-slate-100 text-slate-700 ring-slate-200";
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium ring-1 ring-inset whitespace-nowrap ${cls}`}
    >
      {value.replaceAll("_", " ")}
    </span>
  );
}

export function LangBadge({ value }: { value: string | null | undefined }) {
  const labels: Record<string, string> = {
    en: "EN",
    hi: "HI",
    hinglish: "Hinglish",
    ta: "TA",
  };
  const label = value ? labels[value] || value.toUpperCase() : "—";
  return (
    <span className="inline-flex items-center px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 text-[11px] font-mono">
      {label}
    </span>
  );
}
