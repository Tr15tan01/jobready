"use client";

import { useEffect } from "react";
import Link from "next/link";

/** Last resort for the signed-in pages: the menu stays, and there's a way on. */
export default function DashboardError({ error, reset }: { error: Error; reset: () => void }) {
  useEffect(() => { console.error(error); }, [error]);
  return (
    <main className="mx-auto max-w-lg px-4 py-20 text-center sm:px-6">
      <h1 className="text-2xl font-semibold text-slate-900 dark:text-white">This page ran into a problem</h1>
      <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
        It&apos;s our fault, not yours. Answers that were already scored are saved in Past sessions.
      </p>
      <div className="mt-6 flex flex-wrap justify-center gap-3">
        <button type="button" onClick={reset} className="min-h-11 rounded-xl bg-indigo-600 px-5 text-sm font-semibold text-white hover:bg-indigo-700">Try again</button>
        <Link href="/dashboard/history" className="inline-flex min-h-11 items-center rounded-xl border border-slate-200 px-5 text-sm font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-900">Past sessions</Link>
      </div>
    </main>
  );
}
