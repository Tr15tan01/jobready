"use client";

import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/lib/auth-context";
import { BillingSection } from "@/components/billing-section";
import { DataSection } from "@/components/data-section";
import { VerifyEmailPrompt } from "@/components/verify-email-prompt";
import { LoadingButton, LoadingPanel } from "@/components/ui/spinner";
import { FONT_SIZES, type FontSize, loadFontSize, saveFontSize } from "@/lib/font-size";
import { API_URL } from "@/lib/api-client";


type UsageFeature = { key: string; label: string; used: number; limit: number; remaining: number };
type Usage = { plan: string; period: string; features: UsageFeature[] };
type Plan = {
  key: string;
  name: string;
  price: string;
  tagline: string;
  features: string[];
};


function UsageBar({ feature }: { feature: UsageFeature }) {
  const pct = feature.limit > 0 ? Math.min(100, (feature.used / feature.limit) * 100) : 0;
  // Color shifts as the allowance runs down, so "nearly out" is visible
  // at a glance rather than requiring the user to read the numbers.
  const tone = pct >= 100 ? "bg-red-500" : pct >= 75 ? "bg-amber-500" : "bg-emerald-500";
  return (
    <div>
      <div className="mb-1 flex justify-between text-xs">
        <span className="text-slate-600 dark:text-slate-300">{feature.label}</span>
        <span className={pct >= 100 ? "font-medium text-red-600" : "text-slate-500 dark:text-slate-400"}>
          {feature.used} / {feature.limit}
        </span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
        <div className={`h-full rounded-full transition-all motion-reduce:transition-none ${tone}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export default function SettingsPage() {
  const { accessToken: token, user, refreshUser, logout } = useAuth();

  const [usage, setUsage] = useState<Usage | null>(null);
  const [plans, setPlans] = useState<Plan[]>([]);
  const [loading, setLoading] = useState(true);

  const [name, setName] = useState("");
  const [fontSize, setFontSize] = useState<FontSize>("default");
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileMsg, setProfileMsg] = useState<string | null>(null);

  const [pw, setPw] = useState({ current: "", next: "", confirm: "" });
  const [savingPw, setSavingPw] = useState(false);
  const [pwMsg, setPwMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const headers = useCallback(
    () => ({ ...(token ? { Authorization: `Bearer ${token}` } : {}), "Content-Type": "application/json" }),
    [token]
  );

  useEffect(() => setFontSize(loadFontSize()), []);

  useEffect(() => {
    if (user) {
      setName(user.full_name ?? "");
    }
  }, [user]);

  useEffect(() => {
    if (!token) return;
    Promise.all([
      fetch(`${API_URL}/api/v1/usage`, { headers: headers() }).then((r) => (r.ok ? r.json() : null)),
      fetch(`${API_URL}/api/v1/usage/plans`).then((r) => (r.ok ? r.json() : null)),
    ])
      .then(([u, p]) => {
        setUsage(u);
        setPlans(p?.plans ?? []);
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [token, headers]);

  async function saveProfile() {
    setSavingProfile(true);
    setProfileMsg(null);
    const res = await fetch(`${API_URL}/api/v1/me`, {
      method: "PATCH",
      headers: headers(),
      // The app is English-only for now, so AI feedback follows suit.
      body: JSON.stringify({ full_name: name, locale: "en" }),
    });
    setSavingProfile(false);
    setProfileMsg(res.ok ? "Saved." : "Could not save your changes.");
    if (res.ok) await refreshUser();
  }

  async function changePassword() {
    if (pw.next !== pw.confirm) {
      setPwMsg({ ok: false, text: "New passwords don't match." });
      return;
    }
    setSavingPw(true);
    setPwMsg(null);
    const res = await fetch(`${API_URL}/api/v1/me/change-password`, {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({ current_password: pw.current, new_password: pw.next }),
    });
    setSavingPw(false);
    if (res.ok) {
      // Changing the password bumps token_version server-side, which
      // revokes every existing session including this one.
      setPwMsg({ ok: true, text: "Password changed. Signing you out of all devices..." });
      setTimeout(async () => {
        await logout("/login");
      }, 1800);
    } else {
      const body = await res.json().catch(() => ({}));
      setPwMsg({ ok: false, text: body.detail ?? "Could not change your password." });
    }
  }

  const currentPlan = usage?.plan ?? "free";

  return (
    <main className="mx-auto max-w-3xl px-4 py-8 sm:px-6 sm:py-10">
      <h1 className="mb-6 text-xl sm:text-2xl font-semibold text-slate-900 dark:text-slate-50">Settings</h1>

      {loading ? (
        <LoadingPanel label="Loading your settings..." />
      ) : (
        <div className="animate-stagger space-y-6">
          {/* Profile */}
          <section className="rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-4 font-medium text-slate-900 dark:text-slate-50">Profile</h2>
            <div className="space-y-3">
              <div>
                <label className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Email</label>
                <p className="text-sm text-slate-700 dark:text-slate-300">{user?.email}</p>
                <VerifyEmailPrompt />
              </div>
              <div>
                <label htmlFor="name" className="mb-1 block text-xs text-slate-500 dark:text-slate-400">Full name</label>
                <input
                  id="name"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm outline-none focus:border-indigo-400 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
                />
              </div>
              <div className="flex items-center gap-3">
                <LoadingButton onClick={saveProfile} loading={savingProfile} loadingText="Saving...">
                  Save changes
                </LoadingButton>
                {profileMsg && <span className="text-sm text-slate-500 dark:text-slate-400">{profileMsg}</span>}
              </div>
            </div>
          </section>

          {/* Display */}
          <section className="rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-1 font-medium text-slate-900 dark:text-slate-50">Display</h2>
            <p className="mb-4 text-xs text-slate-500 dark:text-slate-400">
              Text size applies across the whole app and is saved on this device.
            </p>
            <div role="radiogroup" aria-label="Text size" className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {FONT_SIZES.map((f) => {
                const active = fontSize === f.value;
                return (
                  <button
                    key={f.value}
                    type="button"
                    role="radio"
                    aria-checked={active}
                    onClick={() => { setFontSize(f.value); saveFontSize(f.value); }}
                    className={`flex flex-col items-center gap-1 rounded-xl border-2 px-3 py-3 transition motion-reduce:transition-none ${
                      active
                        ? "border-indigo-600 bg-indigo-50 text-indigo-700 dark:bg-indigo-950/50 dark:text-indigo-300"
                        : "border-slate-200 text-slate-600 hover:border-indigo-300 dark:border-slate-700 dark:text-slate-300"
                    }`}
                  >
                    <span style={{ fontSize: `${f.px}px` }} className="font-semibold leading-none">Aa</span>
                    <span className="text-xs">{f.label}</span>
                  </button>
                );
              })}
            </div>
          </section>

          {/* Password */}
          <section className="rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-1 font-medium text-slate-900 dark:text-slate-50">Password</h2>
            <p className="mb-4 text-xs text-slate-500 dark:text-slate-400">
              Changing your password signs you out everywhere, on every device.
            </p>
            <div className="space-y-3">
              <input
                type="password" placeholder="Current password" value={pw.current}
                onChange={(e) => setPw({ ...pw, current: e.target.value })}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm outline-none focus:border-indigo-400 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              />
              <input
                type="password" placeholder="New password (min. 8 characters)" value={pw.next} minLength={8}
                onChange={(e) => setPw({ ...pw, next: e.target.value })}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm outline-none focus:border-indigo-400 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              />
              <input
                type="password" placeholder="Repeat new password" value={pw.confirm}
                onChange={(e) => setPw({ ...pw, confirm: e.target.value })}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm outline-none focus:border-indigo-400 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
              />
              {pwMsg && (
                <p className={`text-sm ${pwMsg.ok ? "text-emerald-600" : "text-red-600"}`}>{pwMsg.text}</p>
              )}
              <LoadingButton
                onClick={changePassword}
                loading={savingPw}
                loadingText="Updating..."
                disabled={!pw.current || pw.next.length < 8}
              >
                Change password
              </LoadingButton>
            </div>
          </section>

          {/* Usage */}
          {usage && (
            <section className="rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
              <h2 className="mb-1 font-medium text-slate-900 dark:text-slate-50">This month&apos;s usage</h2>
              <p className="mb-4 text-xs text-slate-500 dark:text-slate-400">
                Resets on the 1st. You&apos;re on the <span className="font-medium capitalize">{currentPlan}</span> plan.
              </p>
              <div className="space-y-3">
                {usage.features.map((f) => <UsageBar key={f.key} feature={f} />)}
              </div>
            </section>
          )}

          <BillingSection plans={plans} currentPlan={currentPlan} />
          <DataSection />
        </div>
      )}
    </main>
  );
}
