"use client";

import { useEffect, useRef, useState } from "react";
import { RefreshCw, ShieldCheck, VideoOff } from "lucide-react";
import { GradientSpinner } from "@/components/ui/spinner";
import { expressionOf, lookOf, summarizeFace, type FaceSample, type VisualDelivery } from "@/lib/face-signals";

const MODEL_URL =
  "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task";
// Must match the version in package.json, which is pinned for this reason.
const WASM_URL = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.35/wasm";
const DEVICE_KEY = "jr_camera_device";
// Analyze up to 10 frames a second, and rest twice as long as each one took,
// so the page stays responsive on slow laptops and phones.
const SAMPLE_EVERY_MS = 100;
const REST_FACTOR = 2;

type Status = "starting" | "running" | "preview-only" | "error";
type Landmarker = import("@mediapipe/tasks-vision").FaceLandmarker;

/** A specific, actionable message for each way getUserMedia can fail. */
function cameraErrorMessage(err: unknown): string {
  if (typeof window !== "undefined" && !window.isSecureContext) {
    return "The camera only works on a secure (https) page.";
  }
  const name = err instanceof DOMException ? err.name : "";
  switch (name) {
    case "NotAllowedError":
    case "SecurityError":
      return "Camera permission is blocked. Allow it in your browser's site settings, then press Try again.";
    case "NotFoundError":
    case "OverconstrainedError":
      return "No camera was found. Check it's connected and not switched off (some laptops have a camera key or privacy shutter).";
    case "NotReadableError":
    case "AbortError":
      return "Your camera is being used by another app (Zoom, Teams, the Camera app…). Close it, then press Try again.";
    default:
      return "We couldn't start your camera.";
  }
}

async function openCamera(deviceId: string | null): Promise<MediaStream> {
  if (!navigator.mediaDevices?.getUserMedia) {
    throw new DOMException("getUserMedia unavailable", "NotFoundError");
  }
  // Loose constraints: `ideal` never fails on a camera that can't match it.
  // The preview is cropped to portrait on screen, so any camera shape works.
  const attempts: MediaStreamConstraints[] = [
    { video: { ...(deviceId ? { deviceId: { exact: deviceId } } : { facingMode: "user" }), width: { ideal: 640 }, height: { ideal: 480 } } },
    { video: deviceId ? { deviceId: { exact: deviceId } } : true },
    { video: true },
  ];
  let lastErr: unknown;
  for (const constraints of attempts) {
    try {
      return await navigator.mediaDevices.getUserMedia(constraints);
    } catch (err) {
      lastErr = err;
      // Permission problems won't be fixed by different constraints.
      if (err instanceof DOMException && (err.name === "NotAllowedError" || err.name === "SecurityError")) break;
    }
  }
  throw lastErr;
}

/**
 * Face analysis model, on the CPU. The GPU is barely faster per frame, but its
 * first frame froze the whole page for 13 seconds on common Intel graphics.
 */
async function loadLandmarker(): Promise<Landmarker> {
  const { FaceLandmarker, FilesetResolver } = await import("@mediapipe/tasks-vision");
  const fileset = await FilesetResolver.forVisionTasks(WASM_URL);
  const options = (delegate: "GPU" | "CPU") => ({
    baseOptions: { modelAssetPath: MODEL_URL, delegate },
    runningMode: "VIDEO" as const,
    outputFacialTransformationMatrixes: true,
    outputFaceBlendshapes: true,
    numFaces: 1,
  });
  try {
    return await FaceLandmarker.createFromOptions(fileset, options("CPU"));
  } catch {
    return await FaceLandmarker.createFromOptions(fileset, options("GPU"));
  }
}

/**
 * On-device visual coaching. Everything runs in the browser; no frame ever
 * leaves it.
 *
 * `active` is the single switch. The moment it goes false, the camera and
 * analysis loop stop immediately — before transcription, not after — and
 * the summary is passed to `onMetrics`. Only what happens while `recording`
 * is measured, so getting ready never counts against anyone.
 *
 * The camera starts first and independently of the analysis model, so a
 * device whose GPU/WASM can't run the model still gets a working preview.
 */
export function CameraCoach({
  active,
  recording,
  onMetrics,
}: {
  active: boolean;
  recording: boolean;
  onMetrics: (metrics: VisualDelivery) => void;
}) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const landmarkerRef = useRef<Landmarker | null>(null);
  const samplesRef = useRef<FaceSample[]>([]);
  // When recording started; null while it hasn't.
  const startedRef = useRef<number | null>(null);
  const rafRef = useRef<number | null>(null);
  const onMetricsRef = useRef(onMetrics);
  onMetricsRef.current = onMetrics;

  const [status, setStatus] = useState<Status>("starting");
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [deviceId, setDeviceId] = useState<string | null>(() => {
    try { return typeof window !== "undefined" ? localStorage.getItem(DEVICE_KEY) : null; } catch { return null; }
  });

  useEffect(() => {
    if (!recording) return;
    samplesRef.current = [];
    startedRef.current = performance.now();
    return () => { startedRef.current = null; };
  }, [recording]);

  useEffect(() => {
    if (!active) return;
    let cancelled = false;
    let nextSample = 0;
    let warm = false;
    setStatus("starting");
    setError(null);

    function loop(now: number) {
      const video = videoRef.current;
      const landmarker = landmarkerRef.current;
      if (!video || !landmarker || cancelled) return;
      rafRef.current = requestAnimationFrame(loop);
      const started = startedRef.current;
      // One frame before recording gets the slow first run out of the way.
      if (now < nextSample || (started === null && warm)) return;
      // detectForVideo throws before the element has a decoded frame.
      if (video.readyState < 2 || video.videoWidth === 0) return;
      warm = true;
      try {
        const result = landmarker.detectForVideo(video, now);
        if (started === null) return;
        const nose = result.faceLandmarks?.[0]?.[1];
        const matrix = result.facialTransformationMatrixes?.[0]?.data;
        const shape = Object.fromEntries((result.faceBlendshapes?.[0]?.categories ?? []).map((c) => [c.categoryName, c.score]));
        samplesRef.current.push({
          t: (now - started) / 1000,
          face: nose && matrix ? { look: lookOf(matrix, shape), x: nose.x, y: nose.y, ...expressionOf(shape) } : null,
        });
      } catch {
        // Drop a bad frame rather than ending the session.
      } finally {
        nextSample = now + Math.max(SAMPLE_EVERY_MS, (performance.now() - now) * (1 + REST_FACTOR));
      }
    }

    (async () => {
      // 1. Camera first — the user sees themselves as soon as possible.
      let stream: MediaStream;
      try {
        stream = await openCamera(deviceId);
      } catch (err) {
        // A remembered camera may have been unplugged: forget it and retry once.
        if (deviceId && err instanceof DOMException && (err.name === "NotFoundError" || err.name === "OverconstrainedError")) {
          try { localStorage.removeItem(DEVICE_KEY); } catch {}
          if (!cancelled) setDeviceId(null);
          return;
        }
        if (!cancelled) { setError(cameraErrorMessage(err)); setStatus("error"); }
        return;
      }
      if (cancelled) { stream.getTracks().forEach((t) => t.stop()); return; }
      streamRef.current = stream;
      const video = videoRef.current;
      if (video) {
        video.srcObject = stream;
        await video.play().catch(() => {});
      }
      // Labels are only available after permission is granted.
      navigator.mediaDevices.enumerateDevices()
        .then((all) => { if (!cancelled) setDevices(all.filter((d) => d.kind === "videoinput")); })
        .catch(() => {});

      // 2. Then the analysis model. If it can't run here, keep the preview.
      try {
        const landmarker = await loadLandmarker();
        if (cancelled) { landmarker.close(); return; }
        landmarkerRef.current = landmarker;
        setStatus("running");
        rafRef.current = requestAnimationFrame(loop);
      } catch {
        if (!cancelled) setStatus("preview-only");
      }
    })();

    // Runs when `active` flips to false (or on unmount): stop EVERYTHING
    // now, then hand over the summary.
    return () => {
      cancelled = true;
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
      streamRef.current?.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
      if (videoRef.current) videoRef.current.srcObject = null;
      landmarkerRef.current?.close();
      landmarkerRef.current = null;
      // Nothing measured (say, a recording being sent again) must not wipe
      // the numbers of the answer that was.
      const summary = summarizeFace(samplesRef.current);
      samplesRef.current = [];
      if (summary) onMetricsRef.current(summary);
    };
  }, [active, attempt, deviceId]);

  function chooseDevice(id: string) {
    try { localStorage.setItem(DEVICE_KEY, id); } catch {}
    setDeviceId(id);
  }

  if (!active) return null;

  return (
    <div className="animate-fade-in mx-auto w-full max-w-[20rem] overflow-hidden rounded-2xl border border-violet-200 sm:max-w-[22rem] dark:border-violet-900">
      {/* Portrait frame: the camera image is cropped to 3:4 on every device. */}
      <div className="relative aspect-[3/4] max-h-[60vh] w-full bg-slate-900">
        <video ref={videoRef} muted playsInline autoPlay className="h-full w-full max-w-full -scale-x-100 object-cover" />
        {status === "running" && (
          // Framing guide — where to keep your face.
          <div aria-hidden="true" className="pointer-events-none absolute inset-x-[18%] top-[14%] bottom-[30%] rounded-[50%] border-2 border-dashed border-white/35" />
        )}
        {status === "starting" && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-slate-900/80 text-sm text-slate-200">
            <GradientSpinner size={40} />
            Starting your camera...
          </div>
        )}
        {status === "error" && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-slate-900 p-5 text-center text-sm text-slate-200">
            <VideoOff size={28} aria-hidden="true" />
            <p>{error}</p>
            <p className="text-xs text-slate-400">You can still answer with audio.</p>
            <button
              type="button"
              onClick={() => setAttempt((a) => a + 1)}
              className="mt-1 inline-flex min-h-10 items-center gap-1.5 rounded-lg bg-white/10 px-4 font-medium text-white hover:bg-white/20"
            >
              <RefreshCw size={14} aria-hidden="true" /> Try again
            </button>
            <a href="/help/permissions" className="text-xs font-medium text-violet-300 underline">How to allow camera access</a>
          </div>
        )}
        {status === "preview-only" && (
          <p className="absolute inset-x-2 bottom-2 rounded-lg bg-slate-900/80 px-2 py-1.5 text-center text-[11px] text-slate-200">
            Face analysis isn&apos;t supported on this device — your preview still works.
          </p>
        )}
      </div>
      {devices.length > 1 && (
        <label className="flex items-center gap-2 border-t border-violet-100 bg-white px-3 py-2 text-xs text-slate-600 dark:border-violet-900 dark:bg-slate-900 dark:text-slate-300">
          <span className="shrink-0 font-medium">Camera</span>
          <select
            value={deviceId ?? streamRef.current?.getVideoTracks()[0]?.getSettings().deviceId ?? ""}
            onChange={(e) => chooseDevice(e.target.value)}
            className="min-w-0 flex-1 truncate rounded-md border border-slate-200 bg-white px-2 py-1 dark:border-slate-700 dark:bg-slate-800"
          >
            {devices.map((d, i) => (
              <option key={d.deviceId || i} value={d.deviceId}>{d.label || `Camera ${i + 1}`}</option>
            ))}
          </select>
        </label>
      )}
      <p className="flex items-center gap-2 bg-violet-50 px-3 py-2 text-xs text-violet-800 dark:bg-violet-950/50 dark:text-violet-200">
        <ShieldCheck size={14} className="shrink-0" aria-hidden="true" />
        <span>
          Analyzed on your device. Video is never recorded or uploaded.{" "}
          <a href="/help/video-privacy" className="font-medium underline">How it works</a>
        </span>
      </p>
    </div>
  );
}
