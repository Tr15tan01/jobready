import Link from "next/link";
import { Contact, LegalPage } from "@/components/legal-page";
import { CONTACT_EMAIL, LEGAL_COUNTRY, OPERATOR, SITE_NAME } from "@/lib/site";

export const metadata = {
  title: "Terms of service",
  description: "The agreement for using JobReady: your content, plans and billing, and what we do and don't promise.",
};

export default function TermsPage() {
  return (
    <LegalPage title="Terms of service">
      <p>
        These terms are the agreement between you and {OPERATOR || SITE_NAME} for using {SITE_NAME}. By creating an
        account you accept them.
      </p>

      <h2>The service</h2>
      <p>
        {SITE_NAME} helps you prepare: resume tools, job matching, and interview and speech practice with
        AI feedback. It is coaching. We don&apos;t promise that you&apos;ll get an interview or a job, and
        AI feedback can be wrong, so use your own judgment.
      </p>

      <h2>Your account</h2>
      <p>You must be at least 16. Keep your password to yourself, and use accurate details. One person per account.</p>

      <h2>Your content</h2>
      <p>
        Your resumes, job descriptions and answers stay yours. You allow us to store and process them only
        to provide the service to you, as described in the <Link href="/privacy">privacy policy</Link>.
      </p>
      <p>
        Suggestions may contain [blanks] for details we don&apos;t know. You are responsible for making sure
        that whatever you tell an employer is true.
      </p>

      <h2>Fair use</h2>
      <p>
        Don&apos;t upload content you have no right to use, impersonate someone, try to get around plan
        limits, or attack or overload the service. We may suspend accounts that do.
      </p>

      <h2>Plans and billing</h2>
      <ul>
        <li>Current prices and limits are on the <Link href="/#pricing">pricing page</Link>. Limits reset on the 1st of each month and unused allowance doesn&apos;t carry over.</li>
        <li>Paid plans renew every month until you cancel. Paddle sells the plan and takes the payment, and its buyer terms also apply.</li>
        <li>You can cancel any time in <Link href="/dashboard/settings#plans">Settings</Link>. Your plan stays active until the end of the month you&apos;ve paid for, then moves to Free. Your data stays.</li>
        <li>For refunds, <Contact fallback="reply to your Paddle receipt" />. Nothing here limits refund or withdrawal rights the law gives you.</li>
        <li>If a price goes up, we&apos;ll tell you before it applies to you, so you can cancel first.</li>
      </ul>

      <h2>Ending the agreement</h2>
      <p>You can delete your account in Settings at any time. This also cancels a paid plan immediately.</p>

      <h2>Liability</h2>
      <p>
        We provide the service with reasonable care, but it may be interrupted or contain errors. As far as
        the law allows, we aren&apos;t liable for indirect losses such as a missed job opportunity, and our
        total liability is limited to what you paid us in the 12 months before the claim. Nothing in these
        terms limits rights you have as a consumer.
      </p>

      {LEGAL_COUNTRY && (
        <>
          <h2>Governing law</h2>
          <p>The law of {LEGAL_COUNTRY} applies, along with any mandatory consumer protection where you live.</p>
        </>
      )}

      <h2>Changes{CONTACT_EMAIL && " and contact"}</h2>
      <p>
        If we change these terms, we&apos;ll update the date above.{CONTACT_EMAIL && <> For questions, <Contact />.</>}
      </p>
    </LegalPage>
  );
}
