"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useAuth } from "@/lib/auth-context";
import { API_URL } from "@/lib/api-client";

type Feature = { key: string; limit: number; remaining: number };

/** "2 of 3 interviews left this month", from the live limits. */
export function Allowance({ feature, noun, note }: { feature: string; noun: string; note?: string }) {
  const { accessToken } = useAuth();
  const [data, setData] = useState<{ f: Feature; plan: string } | null>(null);

  useEffect(() => {
    if (!accessToken) return;
    fetch(`${API_URL}/api/v1/usage`, { headers: { Authorization: `Bearer ${accessToken}` } })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        const f = d?.features.find((x: Feature) => x.key === feature);
        if (f) setData({ f, plan: d.plan });
      })
      .catch(() => {});
  }, [accessToken, feature]);

  if (!data) return null;
  const { f, plan } = data;
  return (
    <span className="text-xs text-slate-500 dark:text-slate-400">
      <strong className={f.remaining === 0 ? "text-rose-600 dark:text-rose-400" : "text-slate-700 dark:text-slate-200"}>
        {f.remaining} of {f.limit}
      </strong>{" "}
      {noun} left this month.{note && f.remaining > 0 && ` ${note}`}
      {f.remaining <= 1 && plan !== "pro" && (
        <> <Link href="/dashboard/settings#plans" className="font-semibold text-indigo-600 underline dark:text-indigo-400">Get more</Link></>
      )}
    </span>
  );
}
