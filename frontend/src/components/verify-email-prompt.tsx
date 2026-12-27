"use client";

import { useState } from "react";
import { useAuth } from "@/lib/auth-context";
import { API_URL } from "@/lib/api-client";

/** Next to an unverified address. Hidden when the server can't send email. */
export function VerifyEmailPrompt() {
  const { user, accessToken } = useAuth();
  const [state, setState] = useState<"idle" | "sending" | "sent" | "failed" | "limited">("idle");
  if (!user || user.email_verified || !user.email_enabled) return null;

  async function send() {
    setState("sending");
    const res = await fetch(`${API_URL}/api/v1/auth/verify-email/resend`, {
      method: "POST", headers: { Authorization: `Bearer ${accessToken}` },
    }).catch(() => null);
    setState(res?.ok ? "sent" : res?.status === 429 ? "limited" : "failed");
  }

  return (
    <span className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-slate-400" aria-live="polite">
      <span className="rounded bg-amber-100 px-1.5 py-0.5 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300">Not verified</span>
      {state === "sent" ? (
        "Email sent. Open the link in it, and check your spam folder too."
      ) : (
        <>
          <button type="button" onClick={send} disabled={state === "sending"} className="min-h-8 font-semibold text-indigo-600 underline disabled:opacity-60 dark:text-indigo-400">
            {state === "sending" ? "Sending..." : "Send verification email"}
          </button>
          {state === "failed" && "Couldn't send it. Please try again later."}
          {state === "limited" && "Too many emails sent. Please try again later."}
        </>
      )}
    </span>
  );
}
