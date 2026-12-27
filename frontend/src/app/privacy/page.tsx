import Link from "next/link";
import { Contact, LegalPage } from "@/components/legal-page";
import { CONTACT_EMAIL, OPERATOR, SITE_NAME } from "@/lib/site";

export const metadata = {
  title: "Privacy policy",
  description: "What JobReady stores, who processes it, how long it's kept, and how to export or delete it.",
};

// Every statement here describes what the code does. If you change what is
// stored, sent to a provider, or deleted, change this page too.
export default function PrivacyPage() {
  return (
    <LegalPage title="Privacy policy">
      <p>
        {OPERATOR && <>{SITE_NAME} is run by {OPERATOR}, which is responsible for your personal data. </>}
        This page says what {SITE_NAME} stores, why, who else handles it, and how you stay in control.
      </p>

      <h2>What we store</h2>
      <ul>
        <li><strong>Account:</strong> your email, name, language, job title if you add one, and a scrambled (hashed) password. If you sign in with Google, we get your name and email from Google and store no password.</li>
        <li><strong>Resumes:</strong> the text of a resume you upload and the sections we extract from it, or the answers you give to build one. We don&apos;t keep the original file.</li>
        <li><strong>Jobs:</strong> the job descriptions you add and your match results.</li>
        <li><strong>Practice:</strong> the questions, the text of your answers, your scores and feedback, numbers about how you spoke (such as pace, pauses, loudness and filler words), and, if you use video, numbers about what was visible (such as how often your eyes were on the camera or you smiled). They are measured in your browser, are never used to identify you, and say nothing about how you feel.</li>
        <li><strong>Plan and usage:</strong> your plan, how much of it you&apos;ve used each month, and a reference to your subscription. We never see your card details.</li>
        <li><strong>Technical logs:</strong> requests to our servers and any errors, used to keep the service secure and working. IP addresses are used to limit abuse.</li>
      </ul>

      <h2>What we don&apos;t store</h2>
      <ul>
        <li><strong>Video.</strong> It is analyzed in your browser and never uploaded. <Link href="/help/video-privacy">How that works</Link>.</li>
        <li><strong>Audio.</strong> It is sent once to be turned into text, and we don&apos;t keep the recording.</li>
      </ul>

      <h2>Why we use it</h2>
      <p>
        To provide the service you signed up for, to keep it secure, and to run your subscription. We
        don&apos;t sell your data, show ads, or use your resume or answers to train AI models of our own.
      </p>

      <h2>Who else processes it</h2>
      <ul>
        <li><strong>Google (Gemini API):</strong> receives resume text, job descriptions, your answers and your audio, to extract, score and transcribe them. Google&apos;s <a href="https://ai.google.dev/gemini-api/terms">Gemini API terms</a> apply.</li>
        <li><strong>Our hosting and database providers:</strong> store and serve the data described above.</li>
        <li><strong>Paddle:</strong> handles payments, invoices and tax as the seller, if you buy a plan.</li>
        <li><strong>Cloudflare Turnstile:</strong> checks that sign-ups come from people, not bots.</li>
        <li><strong>jsDelivr and Google Cloud Storage:</strong> deliver the face-tracking software to your browser if you use video. They see your IP address, never your video.</li>
        <li><strong>Our email provider:</strong> sends account emails such as password resets.</li>
      </ul>
      <p>These providers may process data outside your country.</p>

      <h2>How long we keep it</h2>
      <ul>
        <li>Your resumes, jobs, answers and feedback stay until you delete them or your account.</li>
        <li>Temporary copies of AI results are kept for up to 90 days so we don&apos;t process the same text twice. Those made from your resume are also deleted with your account.</li>
        <li>When you delete your account, everything linked to it is deleted from our live database straight away. Backups and technical logs expire later, on our hosting providers&apos; schedules.</li>
        <li>Paddle keeps invoices for as long as tax law requires.</li>
      </ul>

      <h2>Your controls</h2>
      <p>In <Link href="/dashboard/settings#data">Settings</Link> you can, at any time:</p>
      <ul>
        <li>download everything we store about you as a file,</li>
        <li>delete all your practice sessions, or a single one from <Link href="/dashboard/history">Past sessions</Link>,</li>
        <li>delete your account and everything in it.</li>
      </ul>
      <p>
        You can delete a resume on the Resume page. Depending on where you live, you may also have the
        right to correct your data, object to how it&apos;s used, or complain to your data protection
        authority.{CONTACT_EMAIL && <> For anything Settings doesn&apos;t cover, <Contact />.</>}
      </p>

      <h2>AI feedback</h2>
      <p>
        Scores, match results and suggestions are generated by AI and can be wrong. They are coaching for
        you alone. We don&apos;t share them with employers, and they don&apos;t decide anything about you.
      </p>

      <h2>Age</h2>
      <p>{SITE_NAME} is not for anyone under 16.</p>

      <h2>Changes</h2>
      <p>If we change this policy, we&apos;ll update the date above.</p>
    </LegalPage>
  );
}
