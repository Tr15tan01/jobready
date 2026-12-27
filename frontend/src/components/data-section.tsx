"use client";

import { useState } from "react";
import Link from "next/link";
import { Download } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { API_URL } from "@/lib/api-client";
import { LoadingButton } from "@/components/ui/spinner";

/** Export, history deletion and account deletion, as the privacy policy promises. */
export function DataSection() {
  const { accessToken, logout } = useAuth();
  const [busy, setBusy] = useState<"export" | "history" | "account" | null>(null);
  const [confirming, setConfirming] = useState<"history" | "account" | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const call = (path: string, method = "GET") =>
    fetch(`${API_URL}/api/v1/me${path}`, { method, headers: { Authorization: `Bearer ${accessToken}` } }).catch(() => null);

  async function download() {
    setBusy("export");
    setMsg(null);
    const res = await call("/export");
    if (res?.ok) {
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement("a");
      a.href = url;
      a.download = "jobready-data.json";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
    } else {
      setMsg({ ok: false, text: res?.status === 429 ? "You've downloaded this several times. Please try again in an hour." : "Couldn't prepare your data. Please try again." });
    }
    setBusy(null);
  }

  async function deleteHistory() {
    setBusy("history");
    setMsg(null);
    const res = await call("/practice-history", "DELETE");
    setMsg(res?.ok ? { ok: true, text: "All practice sessions deleted." } : { ok: false, text: "Couldn't delete your sessions. Please try again." });
    setConfirming(null);
    setBusy(null);
  }

  async function deleteAccount() {
    setBusy("account");
    setMsg(null);
    const res = await call("", "DELETE");
    if (res?.ok) {
      await logout("/");
      return;
    }
    const detail = res ? (await res.json().catch(() => ({}))).detail : null;
    setMsg({ ok: false, text: typeof detail === "string" ? detail : "Couldn't delete your account. Please try again." });
    setBusy(null);
  }

  const muted = "text-xs text-slate-500 dark:text-slate-400";
  return (
    <section id="data" className="scroll-mt-24 rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
      <h2 className="mb-4 font-medium text-slate-900 dark:text-slate-50">Your data</h2>
      {msg && (
        <p role={msg.ok ? "status" : "alert"} className={`mb-4 text-sm ${msg.ok ? "text-emerald-700 dark:text-emerald-400" : "text-red-600 dark:text-red-400"}`}>{msg.text}</p>
      )}
      <div className="space-y-5">
        <div>
          <p className={`mb-2 ${muted}`}>Your profile, resumes, jobs, answers and feedback in one JSON file.</p>
          <LoadingButton variant="secondary" onClick={download} loading={busy === "export"} loadingText="Preparing...">
            <Download size={15} aria-hidden="true" /> Download my data
          </LoadingButton>
        </div>

        <div className="border-t border-slate-100 pt-5 dark:border-slate-800">
          <p className={`mb-2 ${muted}`}>
            Removes every interview and speech session with its answers, scores and progress. Resumes and jobs stay. To delete one session, open it in{" "}
            <Link href="/dashboard/history" className="underline">Past sessions</Link>.
          </p>
          {confirming === "history" ? (
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm text-slate-700 dark:text-slate-300">Delete all sessions? This can&apos;t be undone.</span>
              <LoadingButton variant="danger" onClick={deleteHistory} loading={busy === "history"} loadingText="Deleting...">Delete all sessions</LoadingButton>
              <LoadingButton variant="secondary" onClick={() => setConfirming(null)}>Keep them</LoadingButton>
            </div>
          ) : (
            <LoadingButton variant="secondary" onClick={() => setConfirming("history")}>Delete practice history</LoadingButton>
          )}
        </div>

        <div className="border-t border-slate-100 pt-5 dark:border-slate-800">
          <p className={`mb-2 ${muted}`}>
            Permanently removes your account and everything in it. A paid plan is canceled immediately, without waiting for the end of the month.
          </p>
          {confirming === "account" ? (
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm text-slate-700 dark:text-slate-300">Delete your account? This can&apos;t be undone.</span>
              <LoadingButton variant="danger" onClick={deleteAccount} loading={busy === "account"} loadingText="Deleting...">Delete everything</LoadingButton>
              <LoadingButton variant="secondary" onClick={() => setConfirming(null)}>Keep my account</LoadingButton>
            </div>
          ) : (
            <LoadingButton variant="secondary" onClick={() => setConfirming("account")}>Delete my account</LoadingButton>
          )}
        </div>
      </div>
    </section>
  );
}
