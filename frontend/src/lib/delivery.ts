import { API_URL } from "@/lib/api-client";
import type { VisualDelivery } from "@/lib/face-signals";
import type { VoiceDelivery } from "@/lib/voice-signals";

/** How an answer was delivered, as the backend returns it for the user's plan. */
export type Delivery = {
  rows: { key: string; label: string; value: string; note: string; score: number | null; tone: "good" | "fix" | "info" }[];
  hedges: { phrase: string; quote: string }[];
  /** Out of 100. Pro. */
  score: number | null;
  /** Pro. */
  moments: { at: number; seconds: number; text: string }[];
  /** Measured, but on Premium / on Pro. */
  locked: string[];
  locked_pro: string[];
};

/** An older API may leave fields out; one missing list must not break the page. */
export function normalizeDelivery(raw: unknown): Delivery | null {
  const d = raw as Partial<Delivery> | null;
  if (!d || !Array.isArray(d.rows)) return null;
  return {
    rows: d.rows, hedges: d.hedges ?? [], score: d.score ?? null, moments: d.moments ?? [],
    locked: d.locked ?? [], locked_pro: d.locked_pro ?? [],
  };
}

/** The two basics everyone gets, when the server can't answer. */
function basics(visual: VisualDelivery | null, wpm: number | null): Delivery | null {
  const rows: Delivery["rows"] = [];
  if (visual) {
    const good = visual.face_visible_pct >= 85;
    rows.push({ key: "face", label: "Face in frame", value: `${visual.face_visible_pct}%`, score: null, tone: good ? "good" : "fix",
      note: good ? "Well framed throughout." : "You moved out of frame at times." });
  }
  if (wpm != null) {
    const good = wpm >= 120 && wpm <= 165;
    rows.push({ key: "pace", label: "Speaking pace", value: `${Math.round(wpm)} words/min`, score: null, tone: good ? "good" : "fix",
      note: good ? "Comfortable and easy to follow." : "Aim for 120 to 165." });
  }
  return rows.length ? { rows, hedges: [], score: null, moments: [], locked: [], locked_pro: [] } : null;
}

/** Sends the measured numbers (never sound or pictures) and gets the feedback back. */
export async function saveDelivery({ token, sessionId, answerId, visual, voice, wpm }: {
  token: string | null; sessionId: string; answerId: string;
  visual: VisualDelivery | null; voice: VoiceDelivery | null; wpm: number | null;
}): Promise<Delivery | null> {
  try {
    const res = await fetch(`${API_URL}/api/v1/interviews/${sessionId}/answers/${answerId}/delivery`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: JSON.stringify({ visual, voice }),
    });
    if (res.ok) return normalizeDelivery(await res.json()) ?? basics(visual, wpm);
  } catch {}
  // Delivery notes are extra: failing to save them must never hold up the score.
  return basics(visual, wpm);
}
