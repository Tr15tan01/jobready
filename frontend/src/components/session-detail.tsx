"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, Trash2 } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { API_URL } from "@/lib/api-client";
import { SessionReport, type Report } from "@/components/session-report";
import { fmtDate } from "@/components/session-list";
import { LoadingButton } from "@/components/ui/spinner";

export function SessionDetail({ id }: { id: string }) {
  const { accessToken } = useAuth();
  const router = useRouter();
  const [report, setReport] = useState<Report | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function remove() {
    setDeleting(true);
    setError(null);
    const res = await fetch(`${API_URL}/api/v1/interviews/${id}`, {
      method: "DELETE", headers: { Authorization: `Bearer ${accessToken}` },
    }).catch(() => null);
    if (res?.ok) router.replace("/dashboard/history");
    else {
      setError("Couldn't delete this session. Please try again.");
      setDeleting(false);
    }
  }

  return (
    <main className="mx-auto max-w-4xl px-4 py-8 sm:px-6 sm:py-10">
      <Link href="/dashboard/history" className="inline-flex min-h-10 items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white">
        <ArrowLeft size={15} aria-hidden="true" /> Past sessions
      </Link>
      <div className="mb-6 mt-1 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900 sm:text-2xl dark:text-slate-50">{report?.label ?? "Session report"}</h1>
          {report && (
            <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
              {fmtDate(report.created_at)}{report.overall_score != null && <> · <strong className="text-slate-900 dark:text-white">{report.overall_score}/10</strong></>}
            </p>
          )}
        </div>
        {report && !confirming && (
          <LoadingButton variant="secondary" onClick={() => setConfirming(true)}><Trash2 size={15} aria-hidden="true" /> Delete session</LoadingButton>
        )}
      </div>
      {confirming && (
        <div role="alertdialog" aria-label="Delete this session?" className="mb-4 rounded-xl bg-rose-50 p-4 dark:bg-rose-950/30">
          <p className="text-sm text-rose-900 dark:text-rose-200">
            Delete this session for good? Its answers and feedback are removed, and your progress is recalculated without it. It still counts towards this month&apos;s limit.
          </p>
          <div className="mt-3 flex gap-2">
            <LoadingButton variant="danger" onClick={remove} loading={deleting} loadingText="Deleting...">Delete session</LoadingButton>
            <LoadingButton variant="secondary" onClick={() => setConfirming(false)} disabled={deleting}>Keep it</LoadingButton>
          </div>
          {error && <p role="alert" className="mt-2 text-sm text-rose-700 dark:text-rose-300">{error}</p>}
        </div>
      )}
      <SessionReport sessionId={id} onLoaded={setReport} />
    </main>
  );
}
