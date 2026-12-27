"use client";

import { useEffect, useState } from "react";
import { Check } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { api, BrandConfigItem } from "@/lib/api";

const ALL_ACTIONS = ["reattempt", "address_update", "prepaid", "rto"];
const ALL_LANGS = ["en", "hi", "hinglish", "ta"];

export default function BrandPoliciesPage() {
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
    const list = await api.listBrands();
    setBrands(list);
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
      setSavedMsg(`Saved policy for ${brandName.trim()}`);
      await load();
    } finally {
      setSaving(false);
    }
  };

  return (
    <AppShell>
      <div className="mb-6">
        <h1 className="text-[20px] font-semibold tracking-[-0.02em] text-zinc-900">
          Brand Policies
        </h1>
        <p className="text-[13px] text-zinc-500 mt-0.5">
          Per-brand tone, languages, allowed recovery actions, and single-reminder rules.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-5 items-start">
        <form
          onSubmit={handleSave}
          className="lg:col-span-3 bg-white border border-zinc-200/80 rounded-lg shadow-subtle p-5 space-y-5 text-[12.5px]"
        >
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-[11.5px] font-medium text-zinc-600 mb-1.5">
                Brand name
              </label>
              <input
                value={brandName}
                onChange={(e) => setBrandName(e.target.value)}
                className="w-full px-3 py-2 bg-zinc-50 border border-zinc-200/90 rounded-md focus:outline-none focus:bg-white focus:border-zinc-400 focus:ring-2 focus:ring-zinc-900/5 transition-all"
                required
              />
            </div>
            <div>
              <label className="block text-[11.5px] font-medium text-zinc-600 mb-1.5">
                Tone
              </label>
              <select
                value={tone}
                onChange={(e) => setTone(e.target.value)}
                className="w-full px-3 py-2 bg-zinc-50 border border-zinc-200/90 rounded-md focus:outline-none focus:bg-white focus:border-zinc-400 transition-colors cursor-pointer"
              >
                <option value="warm_concise">Warm & concise</option>
                <option value="formal">Formal</option>
                <option value="friendly">Friendly</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-[11.5px] font-medium text-zinc-600 mb-2">
              Allowed languages
            </label>
            <div className="flex flex-wrap gap-1.5">
              {ALL_LANGS.map((l) => {
                const active = languages.includes(l);
                return (
                  <button
                    type="button"
                    key={l}
                    onClick={() => toggle(languages, l, setLanguages)}
                    className={`btn-press px-3 py-1.5 rounded-md border text-[11.5px] font-medium ${
                      active
                        ? "bg-zinc-900 text-white border-zinc-900"
                        : "bg-white text-zinc-600 border-zinc-200 hover:bg-zinc-50"
                    }`}
                  >
                    {l === "hinglish" ? "Hinglish" : l.toUpperCase()}
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <label className="block text-[11.5px] font-medium text-zinc-600 mb-2">
              Allowed recovery actions
            </label>
            <div className="flex flex-wrap gap-1.5">
              {ALL_ACTIONS.map((a) => {
                const active = actions.includes(a);
                return (
                  <button
                    type="button"
                    key={a}
                    onClick={() => toggle(actions, a, setActions)}
                    className={`btn-press px-3 py-1.5 rounded-md border text-[11.5px] font-medium capitalize ${
                      active
                        ? "bg-emerald-700 text-white border-emerald-700"
                        : "bg-white text-zinc-600 border-zinc-200 hover:bg-zinc-50"
                    }`}
                  >
                    {a.replaceAll("_", " ")}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-1">
            <div>
              <label className="block text-[11.5px] font-medium text-zinc-600 mb-1.5">
                Support contact
              </label>
              <input
                value={supportContact}
                onChange={(e) => setSupportContact(e.target.value)}
                className="w-full px-3 py-2 bg-zinc-50 border border-zinc-200/90 rounded-md focus:outline-none focus:bg-white focus:border-zinc-400 transition-colors"
              />
            </div>
            <label className="flex items-center gap-2.5 text-zinc-700 sm:pt-6 cursor-pointer select-none">
              <input
                type="checkbox"
                checked={reminderEnabled}
                onChange={(e) => setReminderEnabled(e.target.checked)}
                className="h-4 w-4 rounded border-zinc-300 accent-zinc-900"
              />
              Send 1 reminder before ops escalation
            </label>
          </div>

          <div className="pt-2 border-t border-zinc-100 flex items-center justify-between gap-3">
            <span className="text-[12px] text-emerald-700 font-medium inline-flex items-center gap-1.5">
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
              className="btn-press px-4 py-2 rounded-md bg-zinc-900 text-white text-[12.5px] font-medium hover:bg-zinc-800 disabled:opacity-50"
            >
              {saving ? "Saving…" : "Save policy"}
            </button>
          </div>
        </form>

        <section className="lg:col-span-2 bg-white border border-zinc-200/80 rounded-lg shadow-subtle p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-[13.5px] font-semibold text-zinc-900">Saved policies</h2>
            <span className="text-[11px] text-zinc-400 tabular-nums">{brands.length}</span>
          </div>
          {brands.length === 0 ? (
            <p className="text-[12.5px] text-zinc-400 leading-relaxed">
              No overrides yet. All brands default to EN, HI, Hinglish, TA, all 4 actions, and 1 reminder.
            </p>
          ) : (
            <div className="space-y-2">
              {brands.map((b) => (
                <button
                  key={b.brand_name}
                  type="button"
                  onClick={() => selectBrand(b)}
                  className="w-full text-left p-3 rounded-md border border-zinc-200/80 hover:border-zinc-300 hover:bg-zinc-50 transition-all text-[12px]"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-zinc-900">{b.brand_name}</span>
                    <span className="text-[10.5px] text-zinc-400">{b.tone.replaceAll("_", " ")}</span>
                  </div>
                  <div className="text-zinc-500 mt-1">
                    {b.allowed_languages.join(", ")} · {b.allowed_actions.length} actions · {b.max_reminders} reminder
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
