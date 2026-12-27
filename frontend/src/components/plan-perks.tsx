"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Crown, Lock } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { API_URL } from "@/lib/api-client";

type PlanInfo = {
  key: string;
  price: string;
  speech_topics: number;
  session_caps: { max_questions: number; max_evaluations: number; max_speech_attempts: number };
  limits: { key: string; limit: number }[];
};

const limitOf = (p: PlanInfo, key: string) => p.limits.find((l) => l.key === key)?.limit ?? 0;

/**
 * What the next plan up adds, on the practice pages. Every number comes from
 * the live config (GET /usage/plans). Nothing is shown on Pro: there's
 * nothing left to offer.
 */
export function PlanPerks({ kind }: { kind: "interview" | "speech" }) {
  const { accessToken } = useAuth();
  const [plans, setPlans] = useState<PlanInfo[]>([]);
  const [plan, setPlan] = useState<string | null>(null);

  useEffect(() => {
    if (!accessToken) return;
    fetch(`${API_URL}/api/v1/usage/plans`).then((r) => (r.ok ? r.json() : null))
      .then((d) => setPlans(d?.plans ?? [])).catch(() => {});
    fetch(`${API_URL}/api/v1/me`, { headers: { Authorization: `Bearer ${accessToken}` } })
      .then((r) => (r.ok ? r.json() : null)).then((d) => setPlan(d?.plan ?? null)).catch(() => {});
  }, [accessToken]);

  const mine = plans.find((p) => p.key === plan);
  const next = plans.find((p) => p.key === (plan === "free" ? "premium" : "pro"));
  if (!mine || !next || plan === "pro") return null;
  const nextName = next.key === "pro" ? "Pro" : "Premium";

  const more =
    kind === "speech"
      ? [
          `${limitOf(next, "speech_practice")} speech sessions a month instead of ${limitOf(mine, "speech_practice")}`,
          `${next.speech_topics} topics per speech type instead of ${mine.speech_topics}`,
          `${next.session_caps.max_speech_attempts} attempts per topic instead of ${mine.session_caps.max_speech_attempts}`,
        ]
      : [
          `${limitOf(next, "interview_session")} interviews a month instead of ${limitOf(mine, "interview_session")}`,
          `Up to ${next.session_caps.max_questions} questions per interview instead of ${mine.session_caps.max_questions}`,
          `${limitOf(next, "learning_plan")} learning plans a month instead of ${limitOf(mine, "learning_plan")}`,
        ];
  const features =
    plan === "free"
      ? kind === "speech"
        ? ["Eye tracking and expression on video answers", "Pauses, voice energy, filler and hedging words on spoken answers", "Your next exercise after every session"]
        : ["A stronger version of every answer, not only the first", "Control questions explained: what didn't hold up, and how to prepare", "Score breakdown and wording fixes on every answer", "Full report: top 3 weaknesses and your next exercise"]
      : ["A delivery score and timeline for every spoken answer", "Delivery trends from session to session"];

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
      <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
        <Crown size={16} className="text-amber-500" aria-hidden="true" /> With {nextName}
      </h2>
      <ul className="mt-3 space-y-2">
        {[...features, ...more].map((t) => (
          <li key={t} className="flex gap-2 text-sm text-slate-600 dark:text-slate-300">
            <Lock size={13} className="mt-1 shrink-0 text-slate-400" aria-hidden="true" /> {t}
          </li>
        ))}
      </ul>
      <Link
        href="/dashboard/settings#plans"
        className="mt-4 flex min-h-11 w-full items-center justify-center rounded-lg bg-indigo-600 px-4 text-sm font-semibold text-white hover:bg-indigo-700"
      >
        Get {nextName} for {next.price}
      </Link>
    </section>
  );
}
