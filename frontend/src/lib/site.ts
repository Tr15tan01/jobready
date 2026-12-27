/** Public site URL for canonical links, sitemap and social previews. */
export const SITE_URL = (process.env.NEXT_PUBLIC_SITE_URL || "https://frontend-khaki-two-25.vercel.app")
  .trim()
  .replace(/\/+$/, "");

export const SITE_NAME = process.env.NEXT_PUBLIC_APP_NAME ?? "JobReady";

/** The person or company running the site, named in the legal pages. */
export const OPERATOR = process.env.NEXT_PUBLIC_LEGAL_NAME?.trim() || "";
/** Where users can reach you. Contact links appear only once this is set. */
export const CONTACT_EMAIL = process.env.NEXT_PUBLIC_CONTACT_EMAIL?.trim() || "";
/** Country whose law governs the terms, e.g. "Georgia". Left out if unset. */
export const LEGAL_COUNTRY = process.env.NEXT_PUBLIC_LEGAL_COUNTRY?.trim() || "";
/** Shown on the legal pages. Change it whenever their text changes. */
export const LEGAL_UPDATED = "December 27, 2026";
