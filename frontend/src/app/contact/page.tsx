import Link from "next/link";
import { notFound } from "next/navigation";
import { SiteHeader } from "@/components/site-header";
import { SiteFooter } from "@/components/site-footer";
import { CONTACT_EMAIL } from "@/lib/site";

export const metadata = { title: "Contact", description: "Questions, problems or feedback about JobReady." };

export default function ContactPage() {
  if (!CONTACT_EMAIL) notFound();
  return (
    <div className="flex min-h-screen flex-col bg-white dark:bg-slate-950">
      <SiteHeader />
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-12 sm:px-6 sm:py-16">
        <h1 className="text-3xl font-bold tracking-tight text-slate-900 dark:text-white">Contact us</h1>
        <p className="mt-3 text-slate-600 dark:text-slate-300">
          Something not working, a question about your plan, or an idea? Write to us.
        </p>
        <a href={`mailto:${CONTACT_EMAIL}`} className="mt-6 inline-flex min-h-11 items-center rounded-xl bg-indigo-600 px-5 text-sm font-semibold text-white hover:bg-indigo-700">
          {CONTACT_EMAIL}
        </a>
        <p className="mt-6 text-sm text-slate-500 dark:text-slate-400">
          To download or delete your data, or cancel a plan, you don&apos;t need to write: it&apos;s all in{" "}
          <Link href="/dashboard/settings" className="font-medium text-indigo-600 underline dark:text-indigo-400">Settings</Link>.
        </p>
      </main>
      <SiteFooter />
    </div>
  );
}
