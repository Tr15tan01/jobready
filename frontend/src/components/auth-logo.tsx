import Link from "next/link";
import { LogoWordmark } from "@/components/ui/logo";

/** Top of every signed-out form: says whose page this is, and leads home. */
export function AuthLogo() {
  return (
    <Link href="/" aria-label="JobReady home" className="mb-8 inline-flex self-start text-slate-900 dark:text-slate-50">
      <LogoWordmark size={32} />
    </Link>
  );
}
