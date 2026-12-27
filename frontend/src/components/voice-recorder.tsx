"use client";

import { useEffect, useRef, useState } from "react";
import { Mic, Square, X } from "lucide-react";
import { API_URL } from "@/lib/api-client";
import { GradientSpinner } from "@/components/ui/spinner";
import { listen, type VoiceDelivery } from "@/lib/voice-signals";

export type RecorderPhase = "idle" | "recording" | "transcribing";

type VoiceResult = {
  answer_id: string;
  transcript: string;
  words_per_minute: number | null;
  filler_word_count: number | null;
};

/** Safari records MP4, most other browsers WebM. */
function recordingType(): string | undefined {
  return ["audio/webm", "audio/mp4"].find((t) => MediaRecorder.isTypeSupported(t));
}

function formatTime(s: number) {
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/**
 * Records audio in memory and uploads once on stop. Reports its phase to
 * the parent, which uses it to switch the camera off the instant
 * recording ends — not after transcription finishes.
 */
export function VoiceRecorder({
  sessionId,
  questionId,
  token,
  onResult,
  onPhaseChange,
  onCancel,
  cancelLabel = "Cancel",
}: {
  sessionId: string;
  questionId: string;
  token: string | null;
  onResult: (result: VoiceResult, voice: VoiceDelivery | null) => void;
  onPhaseChange?: (phase: RecorderPhase) => void;
  /** Shown as a Cancel button while idle (e.g. leave the session). */
  onCancel?: () => void;
  cancelLabel?: string;
}) {
  const [phase, setPhaseState] = useState<RecorderPhase>("idle");
  const [error, setError] = useState<{ text: string; permission?: boolean } | null>(null);
  const [seconds, setSeconds] = useState(0);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const streamRef = useRef<MediaStream | null>(null);
  const listenerRef = useRef<ReturnType<typeof listen> | null>(null);
  const voiceRef = useRef<VoiceDelivery | null>(null);
  const startRef = useRef(0);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  // Set by Cancel so the stop handler discards instead of uploading.
  const cancelledRef = useRef(false);
  // The last recording, kept in memory until it arrives, so a failed upload
  // can be sent again without speaking again.
  const [unsent, setUnsent] = useState<{ blob: Blob; duration: number; voice: VoiceDelivery | null } | null>(null);
  // Aborts an in-flight upload/transcription when the user cancels it.
  const uploadRef = useRef<AbortController | null>(null);

  function setPhase(p: RecorderPhase) {
    setPhaseState(p);
    onPhaseChange?.(p);
  }

  function releaseMic() {
    if (listenerRef.current) voiceRef.current = listenerRef.current.stop();
    listenerRef.current = null;
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    if (timerRef.current) clearInterval(timerRef.current);
  }

  // Never leave the microphone open if the component unmounts mid-recording,
  // and don't deliver a result to a screen that's gone.
  useEffect(() => () => { releaseMic(); uploadRef.current?.abort(); }, []);

  async function start() {
    setError(null);
    setUnsent(null);
    cancelledRef.current = false;
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      setError({ text: "Microphone access was blocked. Allow it in your browser settings, then try again.", permission: true });
      return;
    }
    try {
      streamRef.current = stream;
      const mimeType = recordingType();
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
      chunksRef.current = [];
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      recorder.onstop = handleStop;
      recorderRef.current = recorder;
      startRef.current = Date.now();
      recorder.start();
      listenerRef.current = listen(stream);
      setSeconds(0);
      timerRef.current = setInterval(() => setSeconds((s) => s + 1), 1000);
      setPhase("recording");
    } catch {
      releaseMic();
      setError({ text: "This browser can't record audio. Try an up-to-date Chrome, Edge, Firefox or Safari, or answer in writing." });
    }
  }

  function stop() {
    recorderRef.current?.stop();
    releaseMic();
  }

  function cancel() {
    cancelledRef.current = true;
    recorderRef.current?.stop();
    releaseMic();
  }

  function cancelUpload() {
    uploadRef.current?.abort();
    uploadRef.current = null;
    setError(null);
    setPhase("idle");
  }

  async function handleStop() {
    // Without the ";codecs=..." part, which the server doesn't expect.
    const type = (recorderRef.current?.mimeType || "audio/webm").split(";")[0];
    const blob = new Blob(chunksRef.current, { type });
    chunksRef.current = [];

    if (cancelledRef.current) {
      // Discarded locally — nothing leaves the browser.
      setPhase("idle");
      return;
    }

    await upload(blob, Math.round((Date.now() - startRef.current) / 1000), voiceRef.current);
  }

  async function upload(blob: Blob, duration: number, voice: VoiceDelivery | null) {
    setError(null);
    setPhase("transcribing");
    const form = new FormData();
    form.append("audio", blob, blob.type.includes("mp4") ? "answer.mp4" : "answer.webm");

    const controller = new AbortController();
    uploadRef.current = controller;
    try {
      const res = await fetch(
        `${API_URL}/api/v1/interviews/${sessionId}/answers/voice?question_id=${questionId}&duration_seconds=${duration}`,
        {
          method: "POST",
          headers: token ? { Authorization: `Bearer ${token}` } : {},
          body: form,
          signal: controller.signal,
        }
      );
      if (controller.signal.aborted) return;
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        setError({ text: typeof body.detail === "string" ? body.detail : "We couldn't transcribe that. Please try again." });
        // Sending the same recording again only helps if the server had a problem.
        setUnsent(res.status >= 500 || res.status === 429 ? { blob, duration, voice } : null);
        setPhase("idle");
        return;
      }
      const result = await res.json();
      if (controller.signal.aborted) return;
      setUnsent(null);
      onResult(result, voice);
    } catch {
      if (controller.signal.aborted) return; // cancelled on purpose
      setError({ text: "Couldn't reach the server. Your recording is still here." });
      setUnsent({ blob, duration, voice });
      setPhase("idle");
    } finally {
      if (uploadRef.current === controller) uploadRef.current = null;
    }
  }

  if (phase === "transcribing") {
    return (
      <div role="status" aria-live="polite" className="animate-fade-in flex flex-col items-center gap-3 py-8 text-center">
        <GradientSpinner size={48} />
        <p className="font-medium text-slate-900 dark:text-slate-100">Transcribing your answer...</p>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Camera and microphone are off. Your audio is discarded after transcription.
        </p>
        <button
          type="button"
          onClick={cancelUpload}
          className="mt-1 inline-flex min-h-10 items-center gap-1.5 rounded-lg border border-slate-200 px-4 text-sm font-medium text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
        >
          <X size={15} /> Cancel and record again
        </button>
      </div>
    );
  }

  return (
    <div className="flex flex-col items-center gap-4 py-4">
      {phase === "idle" ? (
        <button
          type="button"
          onClick={start}
          aria-label="Start recording"
          className="flex h-20 w-20 items-center justify-center rounded-full bg-gradient-to-br from-rose-500 to-pink-600 text-white shadow-lg shadow-rose-500/30 transition hover:scale-105 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-rose-300 motion-reduce:transition-none"
        >
          <Mic size={34} />
        </button>
      ) : (
        <button
          type="button"
          onClick={stop}
          aria-label="Stop recording and submit"
          className="relative flex h-20 w-20 items-center justify-center rounded-full bg-rose-600 text-white shadow-lg shadow-rose-600/40 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-rose-300"
        >
          <span className="absolute inset-0 animate-ping rounded-full bg-rose-500 opacity-30 motion-reduce:animate-none" />
          <Square size={28} fill="currentColor" className="relative" />
        </button>
      )}

      <div className="text-center">
        {phase === "idle" ? (
          <p className="font-medium text-slate-900 dark:text-slate-100">{unsent ? "Or tap to record again" : "Tap to start recording"}</p>
        ) : (
          <>
            <p className="flex items-center justify-center gap-2 font-mono text-lg font-semibold text-rose-600">
              <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-rose-600 motion-reduce:animate-none" />
              {formatTime(seconds)}
            </p>
            <p className="text-xs text-slate-500 dark:text-slate-400">Tap the square when you&apos;re finished</p>
          </>
        )}
      </div>

      {phase === "recording" && (
        <button
          type="button"
          onClick={cancel}
          className="flex min-h-10 items-center gap-1.5 rounded-lg border border-slate-200 px-4 text-sm font-medium text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
        >
          <X size={15} /> Cancel and discard
        </button>
      )}
      {phase === "idle" && onCancel && (
        <button
          type="button"
          onClick={onCancel}
          className="flex min-h-10 items-center gap-1.5 rounded-lg border border-slate-200 px-4 text-sm font-medium text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
        >
          <X size={15} /> {cancelLabel}
        </button>
      )}

      {error && (
        <div role="alert" className="max-w-sm rounded-lg bg-red-50 p-3 text-center text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300">
          {error.text}{" "}
          {error.permission && <a href="/help/permissions" className="font-medium underline">How to allow access</a>}
          {unsent && phase === "idle" && (
            <button
              type="button"
              onClick={() => upload(unsent.blob, unsent.duration, unsent.voice)}
              className="mx-auto mt-2 flex min-h-10 items-center rounded-lg bg-indigo-600 px-4 font-semibold text-white hover:bg-indigo-700"
            >
              Send it again
            </button>
          )}
        </div>
      )}
    </div>
  );
}
