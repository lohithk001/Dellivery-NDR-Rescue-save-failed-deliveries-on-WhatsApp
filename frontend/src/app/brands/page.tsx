"use client";

import { useEffect, useState } from "react";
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
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  const load = async () => {
    const list = await api.listBrands();
    setBrands(list);
  };

  useEffect(() => {
    load().catch(() => {});
  }, []);

  const toggle = (list: string[], value: string, setter: (v: string[]) => void) => {
    setter(list.includes(value) ? list.filter((x) => x !== value) : [...list, value]);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.saveBrand(brandName.trim(), {
      tone,
      allowed_languages: languages,
      allowed_actions: actions,
      reminder_enabled: reminderEnabled,
      max_reminders: reminderEnabled ? 1 : 0,
      escalation_policy: "hand_to_ops_after_reminder",
      support_contact: supportContact,
    });
    setSavedMsg(`Saved policy for ${brandName}`);
    await load();
  };

  return (
    <AppShell>
      <div className="mb-6">
        <h1 className="text-xl font-semibold tracking-tight text-slate-900">
          Brand Policy Configuration (G2)
        </h1>
        <p className="text-sm text-slate-500 mt-0.5">
          Configure tone, allowed languages, recovery actions, and single-reminder policy per brand.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <form
          onSubmit={handleSave}
          className="bg-white border border-slate-200 rounded-lg p-5 space-y-4 text-xs"
        >
          <div>
            <label className="block font-medium text-slate-700 mb-1">Brand Name</label>
            <input
              value={brandName}
              onChange={(e) => setBrandName(e.target.value)}
              className="w-full px-3 py-1.5 border border-slate-200 rounded-md"
              required
            />
          </div>
          <div>
            <label className="block font-medium text-slate-700 mb-1">Tone</label>
            <select
              value={tone}
              onChange={(e) => setTone(e.target.value)}
              className="w-full px-3 py-1.5 border border-slate-200 rounded-md bg-white"
            >
              <option value="warm_concise">Warm & Concise</option>
              <option value="formal">Formal</option>
              <option value="friendly">Friendly</option>
            </select>
          </div>
          <div>
            <label className="block font-medium text-slate-700 mb-1">Allowed Languages</label>
            <div className="flex flex-wrap gap-2">
              {ALL_LANGS.map((l) => (
                <button
                  type="button"
                  key={l}
                  onClick={() => toggle(languages, l, setLanguages)}
                  className={`px-2.5 py-1 rounded border text-[11px] font-medium ${
                    languages.includes(l)
                      ? "bg-slate-900 text-white border-slate-900"
                      : "bg-white text-slate-600 border-slate-200"
                  }`}
                >
                  {l.toUpperCase()}
                </button>
              ))}
            </div>
          </div>
          <div>
            <label className="block font-medium text-slate-700 mb-1">Allowed Recovery Actions</label>
            <div className="flex flex-wrap gap-2">
              {ALL_ACTIONS.map((a) => (
                <button
                  type="button"
                  key={a}
                  onClick={() => toggle(actions, a, setActions)}
                  className={`px-2.5 py-1 rounded border text-[11px] font-medium ${
                    actions.includes(a)
                      ? "bg-emerald-700 text-white border-emerald-700"
                      : "bg-white text-slate-600 border-slate-200"
                  }`}
                >
                  {a.replaceAll("_", " ")}
                </button>
              ))}
            </div>
          </div>
          <label className="flex items-center gap-2 text-slate-700">
            <input
              type="checkbox"
              checked={reminderEnabled}
              onChange={(e) => setReminderEnabled(e.target.checked)}
            />
            Send 1 reminder on no reply, then escalate to ops
          </label>
          <div>
            <label className="block font-medium text-slate-700 mb-1">Support Contact</label>
            <input
              value={supportContact}
              onChange={(e) => setSupportContact(e.target.value)}
              className="w-full px-3 py-1.5 border border-slate-200 rounded-md"
            />
          </div>
          {savedMsg && <div className="text-emerald-700 font-medium">{savedMsg}</div>}
          <button
            type="submit"
            className="px-4 py-2 rounded-md bg-slate-900 text-white font-medium hover:bg-slate-800"
          >
            Save Brand Policy
          </button>
        </form>

        <div className="bg-white border border-slate-200 rounded-lg p-5">
          <h2 className="text-sm font-semibold text-slate-900 mb-3">Saved Brand Policies</h2>
          {brands.length === 0 ? (
            <div className="text-xs text-slate-400">
              No brand-specific overrides yet. Defaults allow all 4 languages, all 4 actions, and 1 reminder.
            </div>
          ) : (
            <div className="space-y-3 text-xs">
              {brands.map((b) => (
                <div key={b.brand_name} className="p-3 rounded border border-slate-200 bg-slate-50">
                  <div className="font-semibold text-slate-900">{b.brand_name}</div>
                  <div className="text-slate-600 mt-1">
                    Tone: {b.tone} · Languages: {b.allowed_languages.join(", ")}
                  </div>
                  <div className="text-slate-600">
                    Actions: {b.allowed_actions.join(", ")} · Max reminders: {b.max_reminders}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
