import { SessionList } from "@/components/session-list";

export const metadata = { title: "Past sessions" };

export default function HistoryPage() {
  return (
    <main className="mx-auto max-w-3xl px-4 py-8 sm:px-6 sm:py-10">
      <h1 className="text-xl font-semibold text-slate-900 sm:text-2xl dark:text-slate-50">Past sessions</h1>
      <p className="mb-6 mt-1 text-sm text-slate-500 dark:text-slate-400">Reread your answers and feedback, or delete a session.</p>
      <div className="rounded-2xl border border-slate-200 bg-white p-3 sm:p-4 dark:border-slate-800 dark:bg-slate-900">
        <SessionList />
      </div>
    </main>
  );
}
