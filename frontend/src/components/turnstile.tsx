"use client";

import { useEffect, useRef, useState } from "react";

/**
 * Cloudflare Turnstile captcha. Renders nothing when
 * NEXT_PUBLIC_TURNSTILE_SITE_KEY is unset (local dev) — the backend skips
 * the check too when its TURNSTILE_SECRET_KEY is blank.
 *
 * Tokens are single-use and expire after ~5 minutes, so after a failed
 * submit the parent should remount this (change its `key`) to get a fresh one.
 */
export const TURNSTILE_SITE_KEY = process.env.NEXT_PUBLIC_TURNSTILE_SITE_KEY ?? "";

const SCRIPT_SRC = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";

type TurnstileApi = {
  render: (el: HTMLElement, opts: Record<string, unknown>) => string;
  remove: (widgetId: string) => void;
};

declare global {
  interface Window { turnstile?: TurnstileApi }
}

let scriptPromise: Promise<void> | null = null;

function loadScript(): Promise<void> {
  if (window.turnstile) return Promise.resolve();
  if (!scriptPromise) {
    scriptPromise = new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = SCRIPT_SRC;
      s.async = true;
      s.onload = () => resolve();
      s.onerror = () => { scriptPromise = null; reject(new Error("Turnstile failed to load")); };
      document.head.appendChild(s);
    });
  }
  return scriptPromise;
}

export function Turnstile({ onToken }: { onToken: (token: string | null) => void }) {
  const ref = useRef<HTMLDivElement>(null);
  const onTokenRef = useRef(onToken);
  onTokenRef.current = onToken;
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!TURNSTILE_SITE_KEY) return;
    let widgetId: string | null = null;
    let cancelled = false;
    const fail = () => {
      if (cancelled) return;
      onTokenRef.current(null);
      setFailed(true);
    };

    loadScript()
      .then(() => {
        if (cancelled || !ref.current || !window.turnstile) return;
        widgetId = window.turnstile.render(ref.current, {
          sitekey: TURNSTILE_SITE_KEY,
          theme: "auto",
          callback: (token: string) => { setFailed(false); onTokenRef.current(token); },
          "expired-callback": () => onTokenRef.current(null),
          "error-callback": fail,
          "unsupported-callback": fail,
        });
      })
      .catch(fail);

    return () => {
      cancelled = true;
      onTokenRef.current(null);
      if (widgetId && window.turnstile) window.turnstile.remove(widgetId);
    };
  }, [attempt]);

  if (!TURNSTILE_SITE_KEY) return null;
  return (
    <div>
      <div ref={ref} className="flex min-h-[65px] justify-center" />
      {failed && (
        <p role="alert" className="mt-2 text-sm text-red-600 dark:text-red-400">
          The check that you&apos;re human couldn&apos;t finish. An ad blocker, VPN or strict network can cause this.{" "}
          <button
            type="button"
            onClick={() => { setFailed(false); setAttempt((n) => n + 1); }}
            className="font-semibold underline"
          >
            Try again
          </button>
        </p>
      )}
    </div>
  );
}
