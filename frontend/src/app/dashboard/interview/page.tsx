import { PracticeLayout } from "@/components/practice-layout";

export const metadata = { title: "Interview practice" };

export default function InterviewPage() {
  return (
    <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-10">
      <div className="mb-6">
        <h1 className="text-xl sm:text-2xl font-semibold text-slate-900 dark:text-slate-50">Interview Practice</h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Realistic questions one at a time, with structured feedback after every answer.
        </p>
      </div>
      <PracticeLayout kind="interview" />
    </main>
  );
}
