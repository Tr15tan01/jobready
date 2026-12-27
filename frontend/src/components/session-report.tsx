"use client";

import { useEffect, useState } from "react";
import { Dumbbell, MessageCircleQuestion, ThumbsUp, TriangleAlert } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { API_URL } from "@/lib/api-client";
import { ClaimResult, EvaluationFeedback, LockedNote, ScoreBars, type ClaimCheck, type Evaluation, normalizeEvaluation } from "@/components/evaluation-feedback";
import { DeliveryReport } from "@/components/delivery-report";
import { normalizeDelivery, type Delivery } from "@/lib/delivery";
import { LoadingPanel } from "@/components/ui/spinner";

type Weakness = { title: string; detail: string; score: number | null };
type Attempt = {
  id: string; transcript: string; input_mode: string;
  words_per_minute: number | null; filler_word_count: number | null;
  evaluation: Evaluation | null;
  delivery: Delivery | null;
};
export type Report = {
  id: string; session_type: "interview" | "speech_practice"; label: string; created_at: string; status: string;
  overall_score: number | null; answered: number;
  questions: { number: number; prompt: string; category: string | null; best_score: number | null; checks_number: number | null; attempts: Attempt[] }[];
  strengths: string[]; weaknesses: Weakness[]; locked_weaknesses: number;
  next_exercise: string | null; criteria: Weakness[]; locked: string[];
  claims: (ClaimCheck & { number: number; checks_number: number | null })[];
};

/** Same reason as normalizeEvaluation: never crash on a missing list. */
function normalizeReport(raw: Report): Report {
  return {
    ...raw,
    strengths: raw.strengths ?? [], weaknesses: raw.weaknesses ?? [], criteria: raw.criteria ?? [],
    claims: raw.claims ?? [], locked: raw.locked ?? [], locked_weaknesses: raw.locked_weaknesses ?? 0,
    questions: (raw.questions ?? []).map((q) => ({
      ...q,
      attempts: (q.attempts ?? []).map((a) => ({ ...a, evaluation: a.evaluation ? normalizeEvaluation(a.evaluation) : null, delivery: normalizeDelivery(a.delivery) })),
    })),
  };
}

const card = "rounded-2xl border border-slate-200 bg-white p-4 sm:p-5 dark:border-slate-800 dark:bg-slate-900";
const heading = "flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white";

/** What held the score back, what worked, and every answer with its feedback. */
export function SessionReport({ sessionId, onLoaded }: { sessionId: string; onLoaded?: (r: Report) => void }) {
  const { accessToken } = useAuth();
  const [report, setReport] = useState<Report | null>(null);
  const [failed, setFailed] = useState<string | null>(null);

  useEffect(() => {
    if (!accessToken) return;
    let stale = false;
    fetch(`${API_URL}/api/v1/interviews/${sessionId}/report`, { headers: { Authorization: `Bearer ${accessToken}` } })
      .then(async (r) => {
        if (stale) return;
        if (!r.ok) {
          setFailed(r.status === 404 ? "This session doesn't exist, or you deleted it." : "Couldn't load this report. Please refresh the page.");
          return;
        }
        const data = normalizeReport(await r.json());
        setReport(data);
        onLoaded?.(data);
      })
      .catch(() => { if (!stale) setFailed("Couldn't load this report. Check your connection and refresh the page."); });
    return () => { stale = true; };
    // onLoaded is a notification, not an input: refetching for it would loop.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accessToken, sessionId]);

  if (failed) return <p role="alert" className={`${card} text-sm text-slate-600 dark:text-slate-300`}>{failed}</p>;
  if (!report) return <LoadingPanel label="Putting your report together..." />;
  if (!report.questions.length) return null;

  const locked = [
    ...(report.locked_weaknesses > 0 ? [`${report.locked_weaknesses} more thing${report.locked_weaknesses > 1 ? "s" : ""} that held your score back`] : []),
    ...(report.locked.includes("claims") ? ["Which of your claims held up, why, and how to prepare for them"] : []),
    ...(report.locked.includes("next_exercise") ? ["Your next exercise"] : []),
    ...(report.locked.includes("criteria") ? ["Average score for each skill"] : []),
  ];

  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-2">
        {report.weaknesses.length > 0 && (
          <section className={card}>
            <h2 className={heading}><TriangleAlert size={16} className="text-amber-500" aria-hidden="true" /> What held your score back</h2>
            <ol className="mt-3 space-y-3">
              {report.weaknesses.map((w, i) => (
                <li key={w.title + w.detail} className="flex gap-3 text-sm">
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-amber-100 text-xs font-bold text-amber-800 dark:bg-amber-950/60 dark:text-amber-300">{i + 1}</span>
                  <span className="text-slate-600 dark:text-slate-300">
                    <span className="font-medium text-slate-900 dark:text-white">{w.title}{w.score != null && ` · ${w.score}/10`}</span>
                    <span className="block">{w.detail}</span>
                  </span>
                </li>
              ))}
            </ol>
          </section>
        )}
        {report.strengths.length > 0 && (
          <section className={card}>
            <h2 className={heading}><ThumbsUp size={16} className="text-emerald-500" aria-hidden="true" /> Keep doing this</h2>
            <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm text-slate-600 dark:text-slate-300">
              {report.strengths.map((s) => <li key={s}>{s}</li>)}
            </ul>
          </section>
        )}
        {report.criteria.length > 0 && (
          <section className={card}>
            <h2 className={`${heading} mb-3`}>Average by skill</h2>
            <ScoreBars rows={report.criteria.map((c) => ({ label: c.title, score: c.score ?? 0 }))} />
          </section>
        )}
        {report.next_exercise && (
          <section className="rounded-2xl border border-indigo-200 bg-indigo-50 p-4 sm:p-5 dark:border-indigo-900 dark:bg-indigo-950/30">
            <h2 className={heading}><Dumbbell size={16} className="text-indigo-600 dark:text-indigo-400" aria-hidden="true" /> Your next exercise</h2>
            <p className="mt-2 text-sm text-indigo-950 dark:text-indigo-100">{report.next_exercise}</p>
          </section>
        )}
      </div>

      {report.claims.length > 0 && (
        <section className={card}>
          <h2 className={heading}><MessageCircleQuestion size={16} className="text-violet-600 dark:text-violet-400" aria-hidden="true" /> Would an interviewer believe you?</h2>
          <p className="mb-3 mt-1 text-xs text-slate-500 dark:text-slate-400">
            Control questions tested these claims. This is how your answers sound, not a judgment of what&apos;s true.
          </p>
          <div className="space-y-2">
            {report.claims.map((c) => (
              <ClaimResult key={c.number} check={c} context={c.checks_number ? `question ${c.checks_number}, tested in question ${c.number}` : `question ${c.number}`} />
            ))}
          </div>
        </section>
      )}

      {locked.length > 0 && <LockedNote title="Also in this report on Premium" items={locked} />}

      <section className={card}>
        <h2 className={heading}>Your answers</h2>
        <div className="mt-2 divide-y divide-slate-100 dark:divide-slate-800">
          {report.questions.map((q) => (
            <details key={q.number} className="group py-3" open={report.questions.length === 1}>
              <summary className="flex cursor-pointer list-none items-start justify-between gap-3 text-sm">
                <span className="font-medium text-slate-900 dark:text-white">
                  {q.number}. {q.prompt}
                  {q.checks_number && <span className="block text-xs font-normal text-slate-500 dark:text-slate-400">Control question for your answer to question {q.checks_number}</span>}
                </span>
                <span className="flex shrink-0 items-center gap-2">
                  <span className="font-semibold text-slate-900 dark:text-white">{q.best_score != null ? `${q.best_score}/10` : "Not scored"}</span>
                  <span aria-hidden="true" className="text-slate-400 transition-transform group-open:rotate-45 motion-reduce:transition-none">+</span>
                </span>
              </summary>
              <div className="mt-3 space-y-5">
                {q.attempts.map((a, i) => (
                  <div key={a.id}>
                    <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
                      {q.attempts.length > 1 ? `Attempt ${i + 1}` : "Your answer"}
                      {a.evaluation && q.attempts.length > 1 && ` · ${a.evaluation.score}/10`}
                      {a.words_per_minute != null && ` · ${Math.round(a.words_per_minute)} words a minute`}
                      {a.filler_word_count != null && ` · ${a.filler_word_count} filler word${a.filler_word_count === 1 ? "" : "s"}`}
                    </p>
                    <blockquote className="my-2 whitespace-pre-line border-l-2 border-slate-200 pl-3 text-sm text-slate-700 dark:border-slate-700 dark:text-slate-300">{a.transcript}</blockquote>
                    {a.evaluation && <EvaluationFeedback evaluation={a.evaluation} />}
                    <DeliveryReport delivery={a.delivery} />
                  </div>
                ))}
              </div>
            </details>
          ))}
        </div>
      </section>
    </div>
  );
}
