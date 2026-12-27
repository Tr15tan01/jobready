import { LegalPage } from "@/components/legal-page";

export const metadata = {
  title: "Cookies",
  description: "The one cookie JobReady sets, and what it keeps in your browser's storage.",
};

export default function CookiesPage() {
  return (
    <LegalPage title="Cookies">
      <p>We use only what the site needs to work. There are no advertising or analytics cookies.</p>
      <h2>Cookies</h2>
      <ul>
        <li><strong>jr_authed:</strong> remembers that you&apos;re signed in, so pages open without a detour through the login screen. It holds no personal data and is removed when you sign out.</li>
        <li><strong>jr_oauth_state:</strong> set for 10 minutes if you sign in with Google, to protect that sign-in from tampering.</li>
        <li><strong>Cloudflare Turnstile</strong> may set a cookie on the sign-up page to tell people from bots.</li>
      </ul>
      <h2>Browser storage</h2>
      <p>
        We also keep a few things in your browser&apos;s local storage: your sign-in tokens, when you were
        last active (so we can sign you out after a period of inactivity), and your theme, text size and
        camera choices. Clearing your browser data removes them and signs you out.
      </p>
    </LegalPage>
  );
}
