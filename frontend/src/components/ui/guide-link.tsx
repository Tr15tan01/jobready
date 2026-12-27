import Link from "next/link";
import { BookMarked, ChevronRight, type LucideIcon } from "lucide-react";

/** A full-width row that opens a guide. Same shape as the cards around it. */
export function GuideLink({ href, title, detail, icon: Icon = BookMarked, tile = "bg-indigo-600" }: {
  href: string; title: string; detail: string; icon?: LucideIcon; tile?: string;
}) {
  return (
    <Link
      href={href}
      className="flex w-full items-center gap-3 rounded-xl border border-slate-200 bg-white p-3 transition-colors hover:border-slate-300 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:hover:border-slate-600 dark:hover:bg-slate-800/60"
    >
      <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-white ${tile}`}>
        <Icon size={18} aria-hidden="true" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-sm font-semibold text-slate-900 dark:text-white">{title}</span>
        <span className="block text-xs text-slate-500 dark:text-slate-400">{detail}</span>
      </span>
      <ChevronRight size={16} className="shrink-0 text-slate-400" aria-hidden="true" />
    </Link>
  );
}
