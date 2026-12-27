"use client";

import Link from "next/link";
import { CircleCheck, CircleHelp, Lock, TriangleAlert } from "lucide-react";

/** Whether an answer to a control question backed up an earlier claim. */
export type ClaimCheck = {
  verdict: "holds_up" | "needs_detail" | "mismatch";
  claim: string;
  /** Empty on Free. */
  explanation: string;
  prepare: string;
  first_quote: string;
  second_quote: string;
};

/** Feedback on one answer, as the backend returns it for the user's plan. */
export type Evaluation = {
  score: number;
  strengths: string[];
  improvements: string[];
  missing_points: string[];
  suggested_answer: string | null;
  practice_focus: string | null;
  language_notes: string[];
  criteria_breakdown: Record<string, number> | null;
  claim_check: ClaimCheck | null;
  /** Feedback that exists for this answer but isn't in the user's plan. */
  locked: string[];
};

/**
 * Fills in whatever the server left out. The site and the API are deployed
 * separately, so an older API may not send the newer fields yet, and one
 * missing list must never take the whole page down. Throws only if there is no
 * score, which callers treat as "couldn't score it".
 */
export function normalizeEvaluation(raw: unknown): Evaluation {
  const e = (raw ?? {}) as Partial<Evaluation>;
  if (typeof e.score !== "number") throw new Error("Evaluation without a score");
  const list = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x) => typeof x === "string") : []);
  return {
    score: e.score,
    strengths: list(e.strengths),
    improvements: list(e.improvements),
    missing_points: list(e.missing_points),
    suggested_answer: e.suggested_answer ?? null,
    practice_focus: e.practice_focus ?? null,
    language_notes: list(e.language_notes),
    criteria_breakdown: e.criteria_breakdown ?? null,
    claim_check: e.claim_check ?? null,
    locked: list(e.locked),
  };
}

const LOCKED_LABEL: Record<string, string> = {
  claim_check: "Why your claim did or didn't hold up, and how to prepare for it",
  suggested_answer: "A stronger version, built only from what you said",
  criteria_breakdown: "Score breakdown: where the points were lost",
  language_notes: "Grammar and wording fixes",
};

const criterionLabel = (key: string) => {
  const s = key.replace(/_/g, " ");
  return s.charAt(0).toUpperCase() + s.slice(1);
};

/** Labelled score bars, lowest first: the first row is what to fix. */
export function ScoreBars({ rows }: { rows: { label: string; score: number }[] }) {
  return (
    <ul className="space-y-2">
      {[...rows].sort((a, b) => a.score - b.score).map((r) => (
        <li key={r.label} className="grid grid-cols-[8.5rem_1fr_2.25rem] items-center gap-2 text-xs">
          <span className="truncate text-slate-600 dark:text-slate-300">{r.label}</span>
          <span className="h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
            <span
              className={`block h-full rounded-full ${r.score >= 7 ? "bg-emerald-500" : r.score >= 5 ? "bg-amber-500" : "bg-rose-500"}`}
              style={{ width: `${Math.max(3, r.score * 10)}%` }}
            />
          </span>
          <span className="text-right font-semibold text-slate-900 dark:text-white">{r.score}</span>
        </li>
      ))}
    </ul>
  );
}

function List({ title, tone, items }: { title: string; tone: string; items: string[] }) {
  if (!items.length) return null;
  return (
    <div>
      <p className={`text-sm font-medium ${tone}`}>{title}</p>
      <ul className="list-disc space-y-0.5 pl-5 text-sm text-slate-600 dark:text-slate-300">
        {items.map((s) => <li key={s}>{s}</li>)}
      </ul>
    </div>
  );
}

/** [Blanks] mark details the user never gave; make them impossible to miss. */
function WithBlanks({ text }: { text: string }) {
  return (
    <>
      {text.split(/(\[[^\]]+\])/g).map((part, i) =>
        part.startsWith("[") && part.endsWith("]")
          ? <mark key={i} className="rounded bg-amber-200 px-1 text-amber-950 dark:bg-amber-900/70 dark:text-amber-100">{part}</mark>
          : part
      )}
    </>
  );
}

// Worded as how it sounds, never as what is true: we can't know that.
const VERDICT = {
  holds_up: { label: "Holds up", icon: CircleCheck, cls: "border-emerald-200 bg-emerald-50 text-emerald-950 dark:border-emerald-900 dark:bg-emerald-950/30 dark:text-emerald-100" },
  needs_detail: { label: "Needs detail", icon: CircleHelp, cls: "border-amber-200 bg-amber-50 text-amber-950 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-100" },
  mismatch: { label: "Doesn't match", icon: TriangleAlert, cls: "border-rose-200 bg-rose-50 text-rose-950 dark:border-rose-900 dark:bg-rose-950/30 dark:text-rose-100" },
} as const;

export function ClaimResult({ check, context }: { check: ClaimCheck; context?: string }) {
  const { label, icon: Icon, cls } = VERDICT[check.verdict] ?? VERDICT.needs_detail;
  return (
    <div className={`rounded-lg border p-3 text-sm ${cls}`}>
      <p className="flex items-start gap-2 font-medium">
        <Icon size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
        <span>{label}: {check.claim}{context && <span className="font-normal opacity-80"> · {context}</span>}</span>
      </p>
      {check.first_quote && check.second_quote && (
        <dl className="mt-2 space-y-1 pl-6">
          <div><dt className="inline font-medium">First you said: </dt><dd className="inline">“{check.first_quote}”</dd></div>
          <div><dt className="inline font-medium">Then you said: </dt><dd className="inline">“{check.second_quote}”</dd></div>
        </dl>
      )}
      {check.explanation && <p className="mt-1 pl-6">{check.explanation}</p>}
      {check.prepare && <p className="mt-1 pl-6"><span className="font-medium">Prepare:</span> {check.prepare}</p>}
    </div>
  );
}

export function EvaluationFeedback({ evaluation: e }: { evaluation: Evaluation }) {
  const breakdown = Object.entries(e.criteria_breakdown ?? {});
  const hasBlanks = /\[[^\]]+\]/.test(e.suggested_answer ?? "");
  return (
    <div className="space-y-3">
      {e.claim_check && (
        <div>
          <p className="text-sm font-medium text-slate-900 dark:text-white">Would an interviewer believe this?</p>
          <p className="mb-1.5 text-xs text-slate-500 dark:text-slate-400">
            This was a control question. It tested something you said earlier, and doesn&apos;t change your score.
          </p>
          <ClaimResult check={e.claim_check} />
        </div>
      )}
      <List title="Strong" tone="text-emerald-700 dark:text-emerald-400" items={e.strengths} />
      <List title="Improve" tone="text-amber-700 dark:text-amber-400" items={e.improvements} />
      <List title="Missing" tone="text-slate-700 dark:text-slate-300" items={e.missing_points} />
      {breakdown.length > 0 && (
        <div className="rounded-lg border border-slate-200 p-3 dark:border-slate-700">
          <p className="mb-2 text-sm font-medium text-slate-900 dark:text-white">Score breakdown</p>
          <ScoreBars rows={breakdown.map(([k, v]) => ({ label: criterionLabel(k), score: v }))} />
        </div>
      )}
      {e.suggested_answer && (
        <div className="rounded-lg bg-slate-50 p-3 text-sm text-slate-700 dark:bg-slate-800 dark:text-slate-200">
          <p className="mb-1 font-medium">Try a stronger version</p>
          <p className="whitespace-pre-line leading-relaxed"><WithBlanks text={e.suggested_answer} /></p>
          <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
            {hasBlanks
              ? "Fill the highlighted gaps with your own real details. Only say what is true for you."
              : "Put it in your own words, and check every detail is true for you."}
          </p>
        </div>
      )}
      {e.language_notes?.length > 0 && (
        <div className="rounded-lg bg-sky-50 p-3 text-sm text-sky-950 dark:bg-sky-950/40 dark:text-sky-100">
          <p className="mb-1 font-medium">Wording fixes <span className="font-normal text-sky-800/80 dark:text-sky-200/70">· not part of your score</span></p>
          <ul className="space-y-0.5">{e.language_notes.map((n) => <li key={n}>{n}</li>)}</ul>
        </div>
      )}
      {e.practice_focus && (
        <p className="rounded-lg bg-indigo-50 p-3 text-sm text-indigo-900 dark:bg-indigo-950/40 dark:text-indigo-200">
          <span className="font-semibold">Practice next:</span> {e.practice_focus}
        </p>
      )}
      {e.locked.length > 0 && (
        <LockedNote title="Ready for this answer on Premium" items={e.locked.map((k) => LOCKED_LABEL[k] ?? k)} />
      )}
    </div>
  );
}

/** Names exactly what's locked. No blurred or made-up previews. */
export function LockedNote({ title, items }: { title: string; items: string[] }) {
  return (
    <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm dark:border-amber-900 dark:bg-amber-950/30">
      <p className="flex items-center gap-1.5 font-medium text-amber-950 dark:text-amber-100">
        <Lock size={14} aria-hidden="true" /> {title}
      </p>
      <ul className="mt-1 list-disc pl-5 text-amber-900 dark:text-amber-200">
        {items.map((i) => <li key={i}>{i}</li>)}
      </ul>
      <Link href="/dashboard/settings#plans" className="mt-1.5 inline-block font-semibold text-amber-900 underline dark:text-amber-200">
        See plans
      </Link>
    </div>
  );
}
