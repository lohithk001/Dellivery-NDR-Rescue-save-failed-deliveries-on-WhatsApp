"use client";

import { useEffect, useState } from "react";
import { Check } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { api, BrandConfigItem } from "@/lib/api";

const ALL_ACTIONS = ["reattempt", "address_update", "prepaid", "rto"];
const ALL_LANGS = ["en", "hi", "hinglish", "ta"];

export default function SettingsPage() {
  const [brands, setBrands] = useState<BrandConfigItem[]>([]);
  const [brandName, setBrandName] = useState("boAt");
  const [tone, setTone] = useState("warm_concise");
  const [languages, setLanguages] = useState<string[]>(ALL_LANGS);
  const [actions, setActions] = useState<string[]>(ALL_ACTIONS);
  const [reminderEnabled, setReminderEnabled] = useState(true);
  const [supportContact, setSupportContact] = useState("Dellivery Ops Desk");
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  const load = async () => {
    setBrands(await api.listBrands());
  };

  useEffect(() => {
    load().catch(() => {});
  }, []);

  const selectBrand = (b: BrandConfigItem) => {
    setBrandName(b.brand_name);
    setTone(b.tone);
    setLanguages(b.allowed_languages);
    setActions(b.allowed_actions);
    setReminderEnabled(b.reminder_enabled);
    setSupportContact(b.support_contact);
    setSavedMsg(null);
  };

  const toggle = (list: string[], value: string, setter: (v: string[]) => void) => {
    setter(list.includes(value) ? list.filter((x) => x !== value) : [...list, value]);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSavedMsg(null);
    try {
      await api.saveBrand(brandName.trim(), {
        tone,
        allowed_languages: languages,
        allowed_actions: actions,
        reminder_enabled: reminderEnabled,
        max_reminders: reminderEnabled ? 1 : 0,
        escalation_policy: "hand_to_ops_after_reminder",
        support_contact: supportContact,
      });
      setSavedMsg(`Saved ${brandName.trim()}`);
      await load();
    } finally {
      setSaving(false);
    }
  };

  return (
    <AppShell title="Settings">
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        <form onSubmit={handleSave} className="lg:col-span-7 panel p-5 space-y-5 text-[12.5px]">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-[11.5px] font-medium text-muted mb-1.5">
                Brand name
              </label>
              <input
                value={brandName}
                onChange={(e) => setBrandName(e.target.value)}
                required
                className="w-full h-9 px-3 rounded-lg bg-canvas/50 border border-line focus:outline-none focus:bg-surface focus:border-ink/30"
              />
            </div>
            <div>
              <label className="block text-[11.5px] font-medium text-muted mb-1.5">
                Tone
              </label>
              <select
                value={tone}
                onChange={(e) => setTone(e.target.value)}
                className="w-full h-9 px-3 rounded-lg bg-canvas/50 border border-line focus:outline-none focus:bg-surface focus:border-ink/30 cursor-pointer"
              >
                <option value="warm_concise">Warm and concise</option>
                <option value="formal">Formal</option>
                <option value="friendly">Friendly</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-[11.5px] font-medium text-muted mb-2">
              Languages
            </label>
            <div className="flex flex-wrap gap-2">
              {ALL_LANGS.map((l) => {
                const active = languages.includes(l);
                return (
                  <button
                    type="button"
                    key={l}
                    onClick={() => toggle(languages, l, setLanguages)}
                    className={`press px-3 h-8 rounded-lg border text-[12px] font-medium ${
                      active
                        ? "bg-accent-soft text-accent border-accent/40"
                        : "bg-surface text-muted border-line hover:text-ink"
                    }`}
                  >
                    {l === "hinglish" ? "Hinglish" : l.toUpperCase()}
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <label className="block text-[11.5px] font-medium text-muted mb-2">
              Allowed actions
            </label>
            <div className="flex flex-wrap gap-2">
              {ALL_ACTIONS.map((a) => {
                const active = actions.includes(a);
                return (
                  <button
                    type="button"
                    key={a}
                    onClick={() => toggle(actions, a, setActions)}
                    className={`press px-3 h-8 rounded-lg border text-[12px] font-medium capitalize ${
                      active
                        ? "bg-ink text-white border-ink"
                        : "bg-surface text-muted border-line hover:text-ink"
                    }`}
                  >
                    {a.replaceAll("_", " ")}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-[11.5px] font-medium text-muted mb-1.5">
                Support contact
              </label>
              <input
                value={supportContact}
                onChange={(e) => setSupportContact(e.target.value)}
                className="w-full h-9 px-3 rounded-lg bg-canvas/50 border border-line focus:outline-none focus:bg-surface focus:border-ink/30"
              />
            </div>
            <label className="flex items-center gap-2.5 text-ink sm:pt-6 cursor-pointer select-none">
              <input
                type="checkbox"
                checked={reminderEnabled}
                onChange={(e) => setReminderEnabled(e.target.checked)}
                className="h-4 w-4 accent-[#EB6840]"
              />
              One reminder before escalation
            </label>
          </div>

          <div className="pt-3 border-t border-line flex items-center justify-between gap-3">
            <span className="text-[12px] text-ok font-medium inline-flex items-center gap-1.5">
              {savedMsg && (
                <>
                  <Check className="h-3.5 w-3.5" />
                  {savedMsg}
                </>
              )}
            </span>
            <button
              type="submit"
              disabled={saving}
              className="press h-9 px-4 rounded-lg bg-accent text-white text-[12.5px] font-medium hover:bg-accent-hover disabled:opacity-50"
            >
              {saving ? "Saving" : "Save changes"}
            </button>
          </div>
        </form>

        <section className="lg:col-span-5 panel p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-[14px] font-semibold text-ink">Saved brands</h2>
            <span className="text-[12px] text-muted tabular-nums">{brands.length}</span>
          </div>
          {brands.length === 0 ? (
            <p className="text-[12.5px] text-muted">No overrides configured.</p>
          ) : (
            <div className="divide-y divide-line">
              {brands.map((b) => (
                <button
                  key={b.brand_name}
                  type="button"
                  onClick={() => selectBrand(b)}
                  className="press w-full text-left py-3 hover:bg-canvas/50 rounded-lg px-2 -mx-2 text-[12.5px]"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-ink">{b.brand_name}</span>
                    <span className="text-[11px] text-muted">{b.tone.replaceAll("_", " ")}</span>
                  </div>
                  <div className="text-[11.5px] text-muted mt-0.5">
                    {b.allowed_languages.join(", ")} ({b.allowed_actions.length} actions)
                  </div>
                </button>
              ))}
            </div>
          )}
        </section>
      </div>
    </AppShell>
  );
}
