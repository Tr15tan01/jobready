/**
 * Turns face-tracking output into numbers about delivery. Pure functions: they
 * take one frame's measurements or a list of samples and touch no camera.
 *
 * They describe what is visible (where the eyes point, whether the mouth
 * smiles), never what someone feels. All of it is approximate: a webcam can't
 * tell the lens from the few centimeters around it, so the limits are generous.
 */

export type VisualMoment = { at: number; seconds: number; kind: "down" | "up" | "side" | "out_of_frame" };
export type VisualDelivery = {
  face_visible_pct: number;
  eye_contact_pct: number;
  head_movement_score: number;
  smile_pct: number;
  smiled_at_start: boolean;
  frown_pct: number;
  expression_range: number;
  moments: VisualMoment[];
};

type Look = "camera" | "down" | "up" | "side";
export type FaceSample = {
  /** Seconds since recording started. */
  t: number;
  face: null | { look: Look | null; x: number; y: number; smile: number; frown: number; brows: number };
};

const DEG = 180 / Math.PI;
// How far the eyes turn, in degrees, when the model reports a full 1.0.
const EYE_TURN = 35;
// Looking at your own picture under the camera is still "at the camera", so
// up and down are more forgiving than sideways.
const SIDE_LIMIT = 16, UP_LIMIT = 22, DOWN_LIMIT = 22;
const BLINKING = 0.5;

const SMILING = 0.35, FROWNING = 0.5;
const MIN_LOOK_AWAY = 0.7, MIN_OUT_OF_FRAME = 1;
const HEAD_MOVEMENT_JITTER = 0.06;
const MAX_MOMENTS = 60;

/**
 * Where the eyes point, from the head's direction plus the eyes' own turn.
 * `matrix` is the 4x4 face transform. Null during a blink: closed eyes read as
 * looking down.
 */
export function lookOf(matrix: ArrayLike<number>, shape: Record<string, number>): Look | null {
  const s = (k: string) => shape[k] ?? 0;
  if ((s("eyeBlinkLeft") + s("eyeBlinkRight")) / 2 > BLINKING) return null;

  // The face's distance sits at 14 when columns come first, at 11 when rows do.
  const byColumn = Math.abs(matrix[14]) >= Math.abs(matrix[11]);
  const [fx, fy, fz] = byColumn ? [matrix[8], matrix[9], matrix[10]] : [matrix[2], matrix[6], matrix[10]];
  const [tx, ty, tz] = byColumn ? [matrix[12], matrix[13], matrix[14]] : [matrix[3], matrix[7], matrix[11]];

  // Head direction, relative to the line from the face to the camera, so
  // sitting off-center doesn't count as looking away.
  const headSide = (Math.atan2(fx, fz) - Math.atan2(-tx, -tz)) * DEG;
  const headUp = (Math.atan2(fy, Math.hypot(fx, fz)) - Math.atan2(-ty, Math.hypot(tx, tz))) * DEG;

  // Left and right are the person's own; their left is +x in the camera image.
  const eyesSide = (s("eyeLookOutLeft") + s("eyeLookInRight") - s("eyeLookInLeft") - s("eyeLookOutRight")) / 2;
  const eyesUp = (s("eyeLookUpLeft") + s("eyeLookUpRight") - s("eyeLookDownLeft") - s("eyeLookDownRight")) / 2;

  const side = Math.abs(headSide + eyesSide * EYE_TURN) / SIDE_LIMIT;
  const vertical = headUp + eyesUp * EYE_TURN;
  const upDown = vertical > 0 ? vertical / UP_LIMIT : -vertical / DOWN_LIMIT;
  if (side <= 1 && upDown <= 1) return "camera";
  if (side >= upDown) return "side";
  return vertical > 0 ? "up" : "down";
}

export function expressionOf(shape: Record<string, number>) {
  const s = (k: string) => shape[k] ?? 0;
  return {
    smile: (s("mouthSmileLeft") + s("mouthSmileRight")) / 2,
    frown: (s("browDownLeft") + s("browDownRight")) / 2,
    brows: s("browInnerUp"),
  };
}

const round1 = (n: number) => Math.round(n * 10) / 10;
const pct = (n: number, of: number) => (of ? Math.round((n / of) * 100) : 0);
const spread = (xs: number[]) => {
  const m = xs.reduce((a, b) => a + b, 0) / xs.length;
  return Math.sqrt(xs.reduce((a, b) => a + (b - m) ** 2, 0) / xs.length);
};

export function summarizeFace(samples: FaceSample[]): VisualDelivery | null {
  if (!samples.length) return null;
  const seen = samples.filter((s) => s.face).map((s) => ({ t: s.t, ...s.face! }));
  const looks = seen.filter((s) => s.look);

  let jitter = 0;
  for (let i = 1; i < seen.length; i++) jitter += Math.hypot(seen[i].x - seen[i - 1].x, seen[i].y - seen[i - 1].y);
  const step = seen.length > 1 ? jitter / (seen.length - 1) : 0;

  // Stretches of the same thing in a row. Blinks don't break a stretch.
  const runs: { kind: VisualMoment["kind"] | "camera"; from: number; to: number }[] = [];
  for (const s of samples) {
    const kind = s.face ? s.face.look : "out_of_frame";
    const last = runs[runs.length - 1];
    if (last) last.to = s.t;
    if (kind && last?.kind !== kind) runs.push({ kind, from: s.t, to: s.t });
  }
  const moments: VisualMoment[] = [];
  for (const { kind, from, to } of runs) {
    if (kind !== "camera" && to - from >= (kind === "out_of_frame" ? MIN_OUT_OF_FRAME : MIN_LOOK_AWAY)) {
      moments.push({ at: round1(from), seconds: round1(to - from), kind });
    }
  }

  const first = seen.filter((s) => s.t <= 4);
  return {
    face_visible_pct: pct(seen.length, samples.length),
    eye_contact_pct: pct(looks.filter((s) => s.look === "camera").length, looks.length),
    head_movement_score: Math.min(100, Math.round((step / HEAD_MOVEMENT_JITTER) * 100)),
    smile_pct: pct(seen.filter((s) => s.smile > SMILING).length, seen.length),
    // Three samples, so one noisy frame isn't a smile.
    smiled_at_start: first.filter((s) => s.smile > SMILING).length >= 3,
    // A broad smile lowers the brow too, so only count it without one.
    frown_pct: pct(seen.filter((s) => s.frown > FROWNING && s.smile <= SMILING).length, seen.length),
    // 100 is a very lively face. The jaw is left out: it moves with speech.
    expression_range: seen.length
      ? Math.min(100, Math.round(((spread(seen.map((s) => s.smile)) + spread(seen.map((s) => s.frown)) + spread(seen.map((s) => s.brows))) / 0.45) * 100))
      : 0,
    moments: moments.slice(0, MAX_MOMENTS),
  };
}
