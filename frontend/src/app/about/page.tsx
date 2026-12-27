import { SiteHeader } from "@/components/site-header";
import { SiteFooter } from "@/components/site-footer";

export const metadata = {
  title: "About",
  description: "Why JobReady exists, how its AI feedback works, and what it will never do.",
};

export default function AboutPage() {
  return (
    <div className="min-h-screen bg-white dark:bg-slate-950">
    <SiteHeader />
    <main className="mx-auto max-w-3xl px-4 py-12 sm:px-6 sm:py-16 prose prose-slate dark:prose-invert dark:bg-slate-950">
      <h1>About JobReady</h1>
      <p>
        JobReady is your AI Communication &amp; Career Coach — it helps candidates prepare for
        real interviews and build stronger everyday communication, by analyzing a resume,
        matching it against a target role, and practicing with an AI-led coach that gives
        specific, actionable feedback across interviews and general speaking practice alike.
      </p>
      <h2>Why it exists</h2>
      <p>
        Interview prep is expensive, inconsistent, and hard to access. JobReady gives every
        candidate a private space to practice as many times as they need, without judgment.
      </p>
      <h2>Candidate-first, AI-assisted</h2>
      <p>
        AI in JobReady assists — it does not decide. It never invents experience you didn&apos;t
        have (missing details are left as blanks for you to fill), never claims to predict whether you&apos;ll get hired, and never infers protected
        characteristics like race, gender, age, or disability.
      </p>
      <h2>Privacy by design</h2>
      <p>
        Interview video is never permanently stored. Camera analysis happens locally in your
        browser wherever possible; only derived metrics, transcripts and scores are saved.
      </p>
    </main>
    <SiteFooter />
    </div>
  );
}
