"use client";

import { useState } from "react";
import Link from "next/link";
import { BookMarked } from "lucide-react";
import { InterviewPractice } from "@/components/interview-practice";
import { SpeechPractice } from "@/components/speech-practice";
import { PracticeTips, WhatWeMeasure } from "@/components/practice-tips";
import { PlanPerks } from "@/components/plan-perks";
import { INTERVIEW_TIPS_SLUG, tipsHref } from "@/lib/tips-slugs";

const MEASURED = {
  interview: [
    { color: "bg-indigo-500", label: "Score out of 10", desc: "judged against criteria that fit your field" },
    { color: "bg-emerald-500", label: "Strengths and improvements", desc: "on every answer" },
    { color: "bg-violet-500", label: "Stronger answer", desc: "built only from your own points; first question of a session on Free" },
    { color: "bg-rose-500", label: "Control questions", desc: "test whether your claims hold up, like a real interviewer would" },
    { color: "bg-amber-500", label: "Session report", desc: "what held your score back, and every answer to reread" },
  ],
  speech: [
    { color: "bg-indigo-500", label: "Score out of 10", desc: "against criteria for the speech type" },
    { color: "bg-emerald-500", label: "Pace", desc: "words per minute, when you speak" },
    { color: "bg-amber-500", label: "Face in frame", desc: "video only, analyzed on your device" },
    { color: "bg-violet-500", label: "Stronger version", desc: "built only from your own points; first topic of a session on Free" },
  ],
};

/**
 * Practice area plus side panel. While someone is answering, the panel shows
 * only tips for what they're doing: no plan comparison, nothing to sell.
 */
export function PracticeLayout({ kind }: { kind: "interview" | "speech" }) {
  const [active, setActive] = useState(false);
  const [mode, setMode] = useState<string | null>(null);

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
      {kind === "interview"
        ? <InterviewPractice onStage={(a, m) => { setActive(a); setMode(m); }} />
        : <SpeechPractice onStage={(a, m) => { setActive(a); setMode(m); }} />}
      <div className="space-y-4">
        <PracticeTips key={`${kind}-${mode}`} set={kind} mode={mode} />
        {!active && (
          <>
            <WhatWeMeasure items={MEASURED[kind]} />
            <PlanPerks kind={kind} />
            <Link
              href={kind === "interview" ? `/tips/${INTERVIEW_TIPS_SLUG}` : tipsHref(mode)}
              className="flex items-center gap-3 rounded-2xl border border-orange-200 bg-orange-50 p-4 text-sm font-semibold text-orange-900 transition-colors hover:bg-orange-100 dark:border-orange-900/60 dark:bg-orange-950/30 dark:text-orange-200 dark:hover:bg-orange-900/30"
            >
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-orange-500 text-white"><BookMarked size={17} aria-hidden="true" /></span>
              {kind === "interview" ? "How to answer interview questions →" : "Speaking guides for all six speech types →"}
            </Link>
          </>
        )}
      </div>
    </div>
  );
}
