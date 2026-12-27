"use client";

type Point = {
  recorded_at: string;
  label: string;
  overall_score: number;
  technical_score: number | null;
  communication_score: number | null;
  structure_score: number | null;
};

// Classes, not hex values, so every line stays visible in dark mode.
const SERIES = [
  { key: "overall_score", label: "Overall", cls: "text-slate-900 dark:text-white", width: 3 },
  { key: "technical_score", label: "Technical", cls: "text-blue-600 dark:text-blue-400", width: 1.5 },
  { key: "communication_score", label: "Communication", cls: "text-emerald-600 dark:text-emerald-400", width: 1.5 },
  { key: "structure_score", label: "Structure", cls: "text-amber-600 dark:text-amber-400", width: 1.5 },
] as const;

const W = 640, H = 220, PAD = 32;
const day = (iso: string) => new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });

/** Session scores, oldest to newest. */
export function ProgressChart({ history }: { history: Point[] }) {
  const step = history.length > 1 ? (W - PAD * 2) / (history.length - 1) : 0;
  const y = (v: number) => H - PAD - (v / 10) * (H - PAD * 2);
  const series = SERIES.map((s) => ({
    ...s,
    points: history.flatMap((p, i) => {
      const v = p[s.key];
      return v == null ? [] : [{ x: PAD + i * step, y: y(Number(v)), v, p }];
    }),
  })).filter((s) => s.points.length > 0);
  const first = history[0], last = history[history.length - 1];

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 sm:p-6 dark:border-slate-800 dark:bg-slate-900">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img"
        aria-label={`Scores for ${history.length} sessions. First ${first.overall_score} out of 10, latest ${last.overall_score} out of 10.`}>
        {[0, 5, 10].map((v) => (
          <g key={v}>
            <line x1={PAD} x2={W - PAD} y1={y(v)} y2={y(v)} stroke="currentColor" className="text-slate-200 dark:text-slate-700" />
            <text x={PAD - 8} y={y(v) + 4} textAnchor="end" fontSize={11} fill="currentColor" className="text-slate-500 dark:text-slate-400">{v}</text>
          </g>
        ))}
        {/* Overall is drawn last so it sits on top. */}
        {[...series].reverse().map((s) => (
          <g key={s.key} className={s.cls}>
            <polyline points={s.points.map((p) => `${p.x},${p.y}`).join(" ")} fill="none" stroke="currentColor" strokeWidth={s.width} strokeLinejoin="round" />
            {s.points.map((p) => (
              <circle key={p.x} cx={p.x} cy={p.y} r={s.width + 1} fill="currentColor">
                <title>{`${p.p.label}, ${day(p.p.recorded_at)}: ${s.label.toLowerCase()} ${p.v}/10`}</title>
              </circle>
            ))}
          </g>
        ))}
        <text x={PAD} y={H - 8} fontSize={11} fill="currentColor" className="text-slate-500 dark:text-slate-400">{day(first.recorded_at)}</text>
        {history.length > 1 && (
          <text x={W - PAD} y={H - 8} textAnchor="end" fontSize={11} fill="currentColor" className="text-slate-500 dark:text-slate-400">{day(last.recorded_at)}</text>
        )}
      </svg>
      <div className="mt-3 flex flex-wrap gap-3 text-xs text-slate-600 sm:gap-4 dark:text-slate-400">
        {series.map((s) => (
          <span key={s.key} className="flex items-center gap-1.5">
            <span className={`inline-block h-2 w-2 rounded-full bg-current ${s.cls}`} /> {s.label}
          </span>
        ))}
      </div>
      <p className="mt-4 text-sm text-slate-500 dark:text-slate-400">
        Latest session ({last.label}): <span className="font-medium text-slate-900 dark:text-slate-100">{last.overall_score}/10</span>
        {history.length > 1 && <> · First session: {first.overall_score}/10</>}
      </p>
    </div>
  );
}
