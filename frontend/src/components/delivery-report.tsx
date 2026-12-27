import { AudioLines, Clock, Eye, Gauge, ListChecks, MessageCircleQuestion, MessageSquareWarning, Move, Pause, ScanFace, Smile, type LucideIcon } from "lucide-react";
import { LockedNote } from "@/components/evaluation-feedback";
import type { Delivery } from "@/lib/delivery";

const ICONS: Record<string, LucideIcon> = {
  face: ScanFace, eye: Eye, expression: Smile, movement: Move, pace: Gauge, pauses: Pause,
  voice: AudioLines, fillers: MessageSquareWarning, hedging: MessageCircleQuestion,
};
const TONE = {
  good: "text-emerald-700 dark:text-emerald-400",
  fix: "text-amber-700 dark:text-amber-400",
  info: "text-slate-500 dark:text-slate-400",
};

const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

/** The quote with its softening phrase marked. */
function Quote({ phrase, quote }: { phrase: string; quote: string }) {
  const i = quote.indexOf(phrase);
  if (i < 0) return <>“{quote}”</>;
  return (
    <>
      “{quote.slice(0, i)}
      <mark className="rounded bg-amber-200 px-0.5 text-amber-950 dark:bg-amber-900/70 dark:text-amber-100">{phrase}</mark>
      {quote.slice(i + phrase.length)}”
    </>
  );
}

/**
 * How the answer was delivered, as opposed to what was said. The backend
 * decides what each plan sees; locked items are named, never faked.
 */
export function DeliveryReport({ delivery: d }: { delivery: Delivery | null }) {
  if (!d || !d.rows.length) return null;
  return (
    <section className="animate-fade-in mt-4 rounded-xl border border-slate-200 p-4 dark:border-slate-700">
      <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
        <ListChecks size={16} className="text-indigo-600 dark:text-indigo-400" aria-hidden="true" /> How you delivered it
      </h3>
      <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">Rough coaching signals. They never change your answer&apos;s score.</p>

      {d.score != null && (
        <div className="mt-3 rounded-lg bg-slate-50 p-3 dark:bg-slate-800/60">
          <div className="flex items-baseline justify-between gap-3">
            <p className="text-sm font-medium text-slate-900 dark:text-white">Delivery score</p>
            <p className="text-lg font-semibold text-slate-900 dark:text-white">{d.score}<span className="text-xs font-normal text-slate-500 dark:text-slate-400">/100</span></p>
          </div>
          <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
            <div className={`h-full rounded-full ${d.score >= 70 ? "bg-emerald-500" : d.score >= 50 ? "bg-amber-500" : "bg-rose-500"}`} style={{ width: `${Math.max(3, d.score)}%` }} />
          </div>
          <p className="mt-1.5 text-xs text-slate-500 dark:text-slate-400">
            How confidently you come across, from your eye line, pace, pauses, voice and word choice. Expression isn&apos;t scored.
          </p>
        </div>
      )}

      <ul className="mt-1 divide-y divide-slate-100 dark:divide-slate-800">
        {d.rows.map((r) => {
          const Icon = ICONS[r.key] ?? ListChecks;
          return (
            <li key={r.key} className="flex items-start gap-3 py-2.5">
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600 dark:bg-indigo-950/50 dark:text-indigo-300">
                <Icon size={16} aria-hidden="true" />
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex items-baseline justify-between gap-2">
                  <p className="text-sm text-slate-700 dark:text-slate-300">{r.label}</p>
                  <p className="shrink-0 text-sm font-semibold text-slate-900 dark:text-white">{r.value}</p>
                </div>
                <p className={`text-xs ${TONE[r.tone] ?? TONE.info}`}>{r.note}</p>
                {r.key === "hedging" && d.hedges.length > 0 && (
                  <ul className="mt-1 space-y-0.5 text-xs text-slate-600 dark:text-slate-300">
                    {d.hedges.map((h, i) => <li key={i}><Quote {...h} /></li>)}
                  </ul>
                )}
              </div>
            </li>
          );
        })}
      </ul>

      {d.moments.length > 0 && (
        <div className="mt-2 border-t border-slate-100 pt-3 dark:border-slate-800">
          <p className="flex items-center gap-2 text-sm font-medium text-slate-900 dark:text-white">
            <Clock size={15} className="text-indigo-600 dark:text-indigo-400" aria-hidden="true" /> Moments to work on
          </p>
          <ol className="mt-2 space-y-1.5">
            {d.moments.map((m) => (
              <li key={m.at} className="flex gap-3 text-sm text-slate-600 dark:text-slate-300">
                <span className="w-10 shrink-0 font-mono text-xs leading-5 text-slate-500 dark:text-slate-400">{clock(m.at)}</span>
                <span>{m.text} <span className="text-slate-500 dark:text-slate-400">for {m.seconds < 2 ? "a moment" : `${Math.round(m.seconds)} seconds`}</span></span>
              </li>
            ))}
          </ol>
        </div>
      )}

      {d.locked.length > 0
        ? <div className="mt-3"><LockedNote title="Also measured in this answer, on Premium" items={d.locked} /></div>
        : d.locked_pro.length > 0 && <div className="mt-3"><LockedNote title="Also ready for this answer, on Pro" items={d.locked_pro} /></div>}
    </section>
  );
}
