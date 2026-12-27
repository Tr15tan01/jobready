"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ChevronRight, MessageSquare, Mic } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { API_URL } from "@/lib/api-client";
import { LoadingButton, LoadingPanel } from "@/components/ui/spinner";

type Item = {
  id: string; session_type: string; label: string; status: string;
  created_at: string; overall_score: number | null; answered: number;
};

export const fmtDate = (iso: string) =>
  new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

/** Past sessions, newest first. `compact` shows the latest few with a link to the rest. */
export function SessionList({ compact = false }: { compact?: boolean }) {
  const { accessToken } = useAuth();
  const size = compact ? 5 : 20;
  const [items, setItems] = useState<Item[] | null>(null);
  const [more, setMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [failed, setFailed] = useState(false);

  async function load(offset: number) {
    setFailed(false);
    try {
      const r = await fetch(`${API_URL}/api/v1/interviews?limit=${size}&offset=${offset}`, {
        headers: { Authorization: `Bearer ${accessToken}` },
      });
      if (!r.ok) throw new Error();
      const page: Item[] = await r.json();
      setItems((old) => (offset ? [...(old ?? []), ...page] : page));
      setMore(page.length === size);
    } catch {
      setFailed(true);
    }
  }

  useEffect(() => {
    if (accessToken) load(0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accessToken]);

  if (failed && !items) return <p role="alert" className="text-sm text-slate-600 dark:text-slate-300">Couldn&apos;t load your sessions. Please refresh the page.</p>;
  if (!items) return <LoadingPanel label="Loading your sessions..." />;
  if (!items.length) {
    return (
      <p className="text-sm text-slate-500 dark:text-slate-400">
        Nothing here yet. Every session you answer is saved here with its feedback.
      </p>
    );
  }

  return (
    <div>
      <ul className="divide-y divide-slate-100 dark:divide-slate-800">
        {items.map((s) => {
          const Icon = s.session_type === "interview" ? MessageSquare : Mic;
          return (
            <li key={s.id}>
              <Link href={`/dashboard/history/${s.id}`} className="flex min-h-14 items-center gap-3 rounded-lg px-2 py-2 hover:bg-slate-50 dark:hover:bg-slate-800/60">
                <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-white ${s.session_type === "interview" ? "bg-violet-600" : "bg-rose-600"}`}>
                  <Icon size={16} aria-hidden="true" />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-medium text-slate-900 dark:text-white">{s.label}</span>
                  <span className="block text-xs text-slate-500 dark:text-slate-400">
                    {fmtDate(s.created_at)} · {s.answered} question{s.answered === 1 ? "" : "s"} answered
                    {s.status !== "completed" && " · not finished"}
                  </span>
                </span>
                <span className="text-sm font-semibold text-slate-900 dark:text-white">{s.overall_score != null ? `${s.overall_score}/10` : "—"}</span>
                <ChevronRight size={16} className="text-slate-400" aria-hidden="true" />
              </Link>
            </li>
          );
        })}
      </ul>
      {compact && more && (
        <Link href="/dashboard/history" className="mt-3 inline-block text-sm font-semibold text-indigo-600 underline dark:text-indigo-400">All sessions</Link>
      )}
      {!compact && more && (
        <LoadingButton
          variant="secondary" className="mt-4" loading={loadingMore} loadingText="Loading..."
          onClick={async () => { setLoadingMore(true); await load(items.length); setLoadingMore(false); }}
        >
          Show older sessions
        </LoadingButton>
      )}
    </div>
  );
}
