"use client";

import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/lib/auth-context";
import { API_URL } from "@/lib/api-client";
import { fmtDate } from "@/components/session-list";
import { LoadingButton } from "@/components/ui/spinner";

type Plan = { key: string; name: string; price: string; tagline: string; features: string[] };
type Subscription = { plan: string; status: string; current_period_end: string | null; can_cancel: boolean };

const RANK: Record<string, number> = { free: 0, premium: 1, pro: 2 };

/** Plan comparison, checkout, switching and cancelling. */
export function BillingSection({ plans, currentPlan }: { plans: Plan[]; currentPlan: string }) {
  const { accessToken } = useAuth();
  const [sub, setSub] = useState<Subscription | null>(null);
  const [subFailed, setSubFailed] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [changed, setChanged] = useState(false);
  // "cancel", or the key of the plan a subscriber wants to switch to.
  const [confirming, setConfirming] = useState<string | null>(null);

  const loadSub = useCallback(async () => {
    setSubFailed(false);
    const res = await fetch(`${API_URL}/api/v1/billing/subscription`, {
      headers: { Authorization: `Bearer ${accessToken}` },
    }).catch(() => null);
    if (res?.ok) setSub(await res.json());
    else setSubFailed(true);
  }, [accessToken]);

  useEffect(() => { if (accessToken) loadSub(); }, [accessToken, loadSub]);
  useEffect(() => setChanged(new URLSearchParams(window.location.search).has("plan_change")), []);

  async function post(path: string, body?: object) {
    setError(null);
    const res = await fetch(`${API_URL}/api/v1/billing/${path}`, {
      method: "POST",
      headers: { Authorization: `Bearer ${accessToken}`, "Content-Type": "application/json" },
      body: body && JSON.stringify(body),
    }).catch(() => null);
    if (res?.ok) return res.json();
    const detail = res ? (await res.json().catch(() => ({}))).detail : null;
    setError(typeof detail === "string" ? detail : "Couldn't reach the server. Please try again.");
    return null;
  }

  async function choose(plan: string) {
    setBusy(plan);
    const d = await post("checkout", { plan });
    if (d) window.location.href = d.checkout_url;
    // Switching plans returns to this same page, which may not reload.
    if (d && sub?.can_cancel) setChanged(true);
    setConfirming(null);
    setBusy(null);
  }

  async function cancel() {
    setBusy("cancel");
    const d = await post("cancel");
    if (d) setSub(d);
    setConfirming(null);
    setBusy(null);
  }

  const nameOf = (key: string) => plans.find((p) => p.key === key)?.name ?? key;
  const ends = sub?.current_period_end ? fmtDate(sub.current_period_end) : null;
  const canceling = sub?.status === "canceling";
  const target = plans.find((p) => p.key === confirming);
  const note = "mb-4 rounded-lg p-3 text-sm";

  return (
    <section id="plans" className="scroll-mt-24 rounded-xl border border-slate-100 p-6 dark:border-slate-800 dark:bg-slate-900">
      <h2 className="mb-4 font-medium text-slate-900 dark:text-slate-50">Plans</h2>

      {error && <p role="alert" className={`${note} bg-red-50 text-red-700 dark:bg-red-950/40 dark:text-red-300`}>{error}</p>}
      {changed && !error && (
        <p role="status" className={`${note} bg-emerald-50 text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300`}>
          Plan change requested. It shows here once the payment is confirmed, usually within a minute. Refresh to check.
        </p>
      )}
      {canceling && (
        <p role="status" className={`${note} bg-amber-50 text-amber-900 dark:bg-amber-950/40 dark:text-amber-200`}>
          Your {nameOf(sub.plan)} plan is canceled and won&apos;t renew. You keep it {ends ? `until ${ends}` : "until the end of the month you paid for"}, then move to Free. After that you can choose a plan again.
        </p>
      )}
      {sub?.status === "past_due" && (
        <p role="alert" className={`${note} bg-red-50 text-red-700 dark:bg-red-950/40 dark:text-red-300`}>
          Your last payment didn&apos;t go through. Use the link in Paddle&apos;s email to update your card and keep your plan.
        </p>
      )}

      {confirming && (
        <div role="alertdialog" aria-label="Confirm plan change" className={`${note} bg-slate-100 text-slate-800 dark:bg-slate-800 dark:text-slate-100`}>
          <p>
            {confirming === "cancel"
              ? `Cancel ${nameOf(currentPlan)}? You keep it ${ends ? `until ${ends}` : "until the end of the month you paid for"}, then move to Free. Your sessions and resumes stay.`
              : RANK[confirming] > RANK[currentPlan]
                ? `Switch to ${target?.name} (${target?.price})? Your saved payment method is charged now for the rest of this billing month, minus what you already paid for ${nameOf(currentPlan)}.`
                : `Switch to ${target?.name} (${target?.price})? Your limits drop to ${target?.name}'s right away, and the unused part of ${nameOf(currentPlan)} is credited to your next bills.`}
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            {confirming === "cancel" ? (
              <LoadingButton variant="danger" onClick={cancel} loading={busy === "cancel"} loadingText="Canceling...">Cancel {nameOf(currentPlan)}</LoadingButton>
            ) : (
              <LoadingButton onClick={() => choose(confirming)} loading={busy === confirming} loadingText="Switching...">Switch to {target?.name}</LoadingButton>
            )}
            <LoadingButton variant="secondary" onClick={() => setConfirming(null)} disabled={busy !== null}>Keep {nameOf(currentPlan)}</LoadingButton>
          </div>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-3">
        {plans.map((p) => {
          const isCurrent = p.key === currentPlan;
          const up = RANK[p.key] > RANK[currentPlan];
          return (
            <div
              key={p.key}
              className={`flex flex-col rounded-lg border-2 p-4 ${isCurrent ? "border-indigo-400 dark:border-indigo-700" : "border-slate-200 dark:border-slate-700"}`}
            >
              <div className="mb-1 flex items-center justify-between">
                <p className="font-medium text-slate-900 dark:text-slate-50">{p.name}</p>
                {isCurrent && (
                  <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-xs font-medium text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300">current</span>
                )}
              </div>
              <p className="text-lg font-semibold text-slate-900 dark:text-slate-50">{p.price}</p>
              <p className="mb-3 text-xs text-slate-500 dark:text-slate-400">{p.tagline}</p>
              <ul className="mb-4 flex-1 list-disc space-y-1 pl-4 text-xs text-slate-600 dark:text-slate-300">
                {p.features.map((f) => <li key={f}>{f}</li>)}
              </ul>
              {/* Until the subscription is known, a click could skip the
                  confirmation and charge someone who already pays. */}
              {!isCurrent && p.key !== "free" && sub && !canceling && (
                <LoadingButton
                  onClick={() => (sub.can_cancel ? setConfirming(p.key) : choose(p.key))}
                  loading={busy === p.key}
                  loadingText={sub.can_cancel ? "Switching..." : "Opening checkout..."}
                  disabled={busy !== null}
                  variant={!up ? "secondary" : p.key === "pro" ? "accent" : "primary"}
                  className="w-full text-xs"
                >
                  {up ? "Upgrade" : "Switch"} to {p.name}
                </LoadingButton>
              )}
            </div>
          );
        })}
      </div>

      {subFailed && (
        <p role="alert" className="mt-4 text-sm text-slate-600 dark:text-slate-300">
          Couldn&apos;t load your subscription.{" "}
          <button type="button" onClick={loadSub} className="font-semibold text-indigo-600 underline dark:text-indigo-400">Try again</button>
        </p>
      )}
      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 dark:text-slate-400">
        <p>
          Payments are handled by Paddle. Cancel any time.
          {sub?.can_cancel && ends && ` Your plan renews on ${ends}.`}
        </p>
        {sub?.can_cancel && confirming !== "cancel" && (
          <button type="button" onClick={() => setConfirming("cancel")} className="min-h-9 font-semibold text-slate-700 underline dark:text-slate-200">
            Cancel subscription
          </button>
        )}
      </div>
    </section>
  );
}
