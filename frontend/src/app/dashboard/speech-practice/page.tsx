import { PracticeLayout } from "@/components/practice-layout";

export const metadata = { title: "Speech practice" };

export default function SpeechPracticePage() {
  return (
    <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-10">
      <div className="mb-6">
        <h1 className="text-xl sm:text-2xl font-semibold text-slate-900 dark:text-slate-50">Speech Practice</h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Pick a format, get a random prompt, and speak. Six styles for everyday communication.
        </p>
      </div>
      <PracticeLayout kind="speech" />
    </main>
  );
}
