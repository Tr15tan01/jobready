/**
 * Measures how an answer sounds (pauses, loudness, tone) while it's recorded.
 * Runs in the browser on short slices of sound that are measured and dropped:
 * only the numbers are kept.
 */

export type VoiceDelivery = {
  seconds: number;
  start_delay: number;
  long_pauses: number;
  longest_pause: number;
  level_db: number | null;
  fade_db: number | null;
  pitch_range: number | null;
  moments: { at: number; seconds: number; kind: "pause" }[];
};

export type SoundSample = { t: number; db: number; pitch: number | null };

const EVERY_MS = 50;
const LONG_PAUSE = 2.5;
const MIN_DB = -100;
const MAX_MOMENTS = 60;

const round1 = (n: number) => Math.round(n * 10) / 10;
function at(sorted: number[], q: number) {
  return sorted[Math.min(sorted.length - 1, Math.floor(q * sorted.length))];
}
const sorted = (xs: number[]) => [...xs].sort((a, b) => a - b);

export function loudness(wave: Float32Array): number {
  let sum = 0;
  for (const x of wave) sum += x * x;
  return Math.max(MIN_DB, 10 * Math.log10(sum / wave.length || 1e-10));
}

/** Pitch in Hz by autocorrelation, or null when the slice isn't a clear voice. */
export function pitchOf(wave: Float32Array, rate: number): number | null {
  const skip = Math.max(1, Math.floor(rate / 12000)); // speech pitch needs no more
  const n = Math.floor(wave.length / skip), r = rate / skip;
  const x = new Float32Array(n);
  let mean = 0;
  for (let i = 0; i < n; i++) {
    let v = 0;
    for (let k = 0; k < skip; k++) v += wave[i * skip + k];
    x[i] = v / skip;
    mean += x[i] / n;
  }
  for (let i = 0; i < n; i++) x[i] -= mean;

  const lo = Math.floor(r / 400), hi = Math.min(Math.floor(r / 70), n - 1);
  const score = new Float32Array(hi + 1);
  let best = 0;
  for (let lag = lo; lag <= hi; lag++) {
    let ab = 0, aa = 0, bb = 0;
    for (let i = 0; i + lag < n; i++) { ab += x[i] * x[i + lag]; aa += x[i] ** 2; bb += x[i + lag] ** 2; }
    score[lag] = aa && bb ? ab / Math.sqrt(aa * bb) : 0;
    best = Math.max(best, score[lag]);
  }
  if (best < 0.6) return null;
  // The first strong peak: later ones are the same pitch an octave down.
  for (let lag = lo + 1; lag < hi; lag++) {
    if (score[lag] >= best * 0.9 && score[lag] >= score[lag - 1] && score[lag] >= score[lag + 1]) return r / lag;
  }
  return null;
}

export function summarizeVoice(samples: SoundSample[]): VoiceDelivery | null {
  if (samples.length < 20) return null;
  const end = samples[samples.length - 1].t;
  const dbs = sorted(samples.map((s) => s.db));
  const quiet = at(dbs, 0.1), loud = at(dbs, 0.95);
  const nothing: VoiceDelivery = {
    seconds: round1(end), start_delay: 0, long_pauses: 0, longest_pause: 0, level_db: null, fade_db: null, pitch_range: null, moments: [],
  };
  // Speech is loud, soft, loud. An even level is room noise, or silence.
  if (loud < -60 || loud - quiet < 8) return nothing;
  const limit = Math.max(quiet + 6, loud - 25);

  // A single loud slice is a click, not speech.
  const speaking = samples.map((s, i) =>
    s.db >= limit && ((samples[i - 1]?.db ?? MIN_DB) >= limit || (samples[i + 1]?.db ?? MIN_DB) >= limit));
  const speech = samples.filter((_, i) => speaking[i]);
  if (speech.length < 10) return nothing;

  const moments: VoiceDelivery["moments"] = [];
  let longest = 0;
  for (let i = 1; i < speech.length; i++) {
    const gap = speech[i].t - speech[i - 1].t;
    longest = Math.max(longest, gap);
    if (gap >= LONG_PAUSE) moments.push({ at: round1(speech[i - 1].t), seconds: round1(gap), kind: "pause" });
  }

  const median = (part: SoundSample[]) => at(sorted(part.map((s) => s.db)), 0.5);
  const cut = Math.floor(speech.length * 0.8);
  const pitches = sorted(speech.map((s) => s.pitch).filter((p): p is number => p !== null));
  return {
    seconds: round1(end),
    start_delay: round1(speech[0].t),
    long_pauses: moments.length,
    longest_pause: round1(longest),
    level_db: round1(median(speech)),
    // Under ten seconds there's no "end" to compare.
    fade_db: end >= 10 ? round1(median(speech.slice(0, cut)) - median(speech.slice(cut))) : null,
    pitch_range: pitches.length >= 40 ? round1(12 * Math.log2(at(pitches, 0.9) / at(pitches, 0.1))) : null,
    moments: moments.slice(0, MAX_MOMENTS),
  };
}

/** Listens to the microphone while it records. Never blocks recording: if the browser can't do this, there are simply no voice numbers. */
export function listen(stream: MediaStream): { stop: () => VoiceDelivery | null } {
  try {
    const ctx = new AudioContext();
    ctx.resume().catch(() => {});
    const node = ctx.createAnalyser();
    node.fftSize = 2048;
    ctx.createMediaStreamSource(stream).connect(node);
    const wave = new Float32Array(node.fftSize);
    const samples: SoundSample[] = [];
    const started = performance.now();
    const timer = setInterval(() => {
      if (ctx.state !== "running") return;
      node.getFloatTimeDomainData(wave);
      const db = loudness(wave);
      samples.push({ t: (performance.now() - started) / 1000, db, pitch: db > -55 ? pitchOf(wave, ctx.sampleRate) : null });
    }, EVERY_MS);
    return {
      stop: () => {
        clearInterval(timer);
        ctx.close().catch(() => {});
        return summarizeVoice(samples);
      },
    };
  } catch {
    return { stop: () => null };
  }
}
