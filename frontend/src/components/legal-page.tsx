import { SiteHeader } from "@/components/site-header";
import { SiteFooter } from "@/components/site-footer";
import { CONTACT_EMAIL, LEGAL_UPDATED } from "@/lib/site";

export function LegalPage({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-white dark:bg-slate-950">
      <SiteHeader />
      <main className="prose prose-slate mx-auto max-w-3xl px-4 py-12 sm:px-6 sm:py-16 dark:prose-invert">
        <h1>{title}</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">Last updated: {LEGAL_UPDATED}</p>
        {children}
      </main>
      <SiteFooter />
    </div>
  );
}

/** "email us at …" once an address is configured, otherwise the fallback. */
export function Contact({ fallback = "" }: { fallback?: string }) {
  return CONTACT_EMAIL ? <>email us at <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a></> : <>{fallback}</>;
}
