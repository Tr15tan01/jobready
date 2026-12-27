"""
How an answer was delivered, as opposed to what was said: eye line, pace,
pauses, voice, fillers and hedging, plus the score, the timeline and the trends
built from them.

The browser measures the camera and microphone signals and sends numbers only.
Everything here is plain arithmetic on those numbers and the transcript: no AI
call, so it costs nothing to show again. It describes what could be seen or
heard, never what the person felt, and it never changes the answer's score.
"""
import re
from statistics import mean
from typing import Optional

from app.services.progress_analytics import PACE_HIGH, PACE_LOW
from app.services.speech.metrics import FILLER_WORDS
from app.services.usage import is_paid

HEDGES = {
    "en": ["i think", "i guess", "i suppose", "i feel like", "maybe", "perhaps", "probably", "hopefully",
           "kind of", "sort of", "not sure", "not really sure"],
    "es": ["creo que", "supongo", "quizás", "quizá", "tal vez", "a lo mejor", "más o menos", "no estoy seguro", "no estoy segura"],
    "ka": ["ალბათ", "მგონი", "შეიძლება", "ვფიქრობ"],
}

# Below this there's too little speech for a score to mean anything.
MIN_WORDS, MIN_SECONDS = 20, 10
MIN_PARTS = 3
# Expression is shown but never scored: faces differ with culture and
# disability, and a neutral face isn't a mistake.
WEIGHTS = {"eye": 25, "pace": 20, "pauses": 15, "voice": 15, "fillers": 15, "hedging": 10}

MAX_MOMENTS = 8
MOMENT_JOIN_SECONDS = 0.5  # further apart, they're separate moments
MOMENT_TEXT = {
    "down": "looked down", "up": "looked up", "side": "looked to the side",
    "out_of_frame": "left the frame", "pause": "went silent",
}

TREND_SESSIONS = 12
TREND_MIN_SESSIONS = 4


# ---- Words ----------------------------------------------------------------

def _pattern(phrases: list[str]) -> re.Pattern:
    longest_first = sorted(phrases, key=len, reverse=True)
    return re.compile(rf"\b(?:{'|'.join(map(re.escape, longest_first))})\b", re.IGNORECASE)


def find_hedges(transcript: str, locale: str) -> list[dict]:
    """Softening phrases, each with the user's own words around it, from the
    same sentence."""
    out = []
    for m in _pattern(HEDGES.get(locale, HEDGES["en"])).finditer(transcript):
        before = re.split(r"[.!?…]\s", transcript[:m.start()])[-1].split()[-3:]
        after = re.split(r"(?<=[.!?…])\s", transcript[m.end():])[0].split()[:5]
        out.append({"phrase": m.group(0), "quote": " ".join([*before, m.group(0), *after])})
    return out


def _filler_only(hedges: list[dict], fillers: int, locale: str) -> int:
    """"Kind of" is on both lists. Count it once, as hedging."""
    both = set(FILLER_WORDS.get(locale, FILLER_WORDS["en"]))
    return max(0, fillers - sum(1 for h in hedges if h["phrase"].lower() in both))


# ---- What was measured, as rows -------------------------------------------

def _scale(value: float, worst: float, best: float) -> int:
    """0 at `worst`, 100 at `best`, straight line between."""
    return round(100 * min(1.0, max(0.0, (value - worst) / (best - worst))))


def _row(key: str, label: str, value: str, note: str, score: Optional[int] = None, tone: Optional[str] = None) -> dict:
    return {"key": key, "label": label, "value": value, "note": note, "score": score,
            "tone": tone or ("good" if (score or 0) >= 70 else "fix")}


def _times(n: int) -> str:
    return "once" if n == 1 else "twice" if n == 2 else f"{n} times"


def _eye(v: dict) -> dict:
    pct, away = round(v["eye_contact_pct"]), [m for m in v.get("moments", []) if m["kind"] in ("down", "up", "side")]
    score = _scale(pct, 20, 70)
    if not away:
        note = "Steady eye line." if score >= 70 else "Your eyes were often off the camera."
    else:
        kinds = [m["kind"] for m in away]
        top = max(sorted(set(kinds)), key=kinds.count)
        where = {"down": "down", "up": "up", "side": "to the side"}[top]
        mostly = "" if len(away) == 1 else "mostly "
        note = f"You looked away {_times(len(away))}, {mostly}{where}."
        if score < 70:
            note += " Finish each point looking at the camera."
    return _row("eye", "Eyes on the camera", f"{pct}%", note, score)


def _expression(v: dict) -> Optional[dict]:
    if v.get("smile_pct") is None:
        return None
    parts = ["You smiled near the start." if v.get("smiled_at_start") else "A short smile at the start comes across as friendly."]
    if (v.get("frown_pct") or 0) >= 30:
        parts.append("Your brow was lowered for much of the answer.")
    if v.get("expression_range") is not None and v["expression_range"] < 15:
        parts.append("Your expression changed very little.")
    return _row("expression", "Facial expression", f"Smiling {round(v['smile_pct'])}%", " ".join(parts), tone="info")


def _movement(v: dict) -> dict:
    calm = v["head_movement_score"] <= 70
    return _row("movement", "Head movement", "Calm" if calm else "A lot",
                "Calm and composed." if calm else "Try to keep your head a little stiller.", tone="good" if calm else "fix")


def _pace(wpm: float) -> dict:
    if wpm < PACE_LOW:
        score, note = _scale(wpm, 60, PACE_LOW), f"On the slow side. Aim for {PACE_LOW} to {PACE_HIGH}."
    elif wpm > PACE_HIGH:
        score, note = _scale(wpm, 240, PACE_HIGH), f"Quite fast. Aim for {PACE_LOW} to {PACE_HIGH}, and slow down on key points."
    else:
        score, note = 100, "Comfortable and easy to follow."
    return _row("pace", "Speaking pace", f"{round(wpm)} words/min", note, score)


def _pauses(a: dict) -> dict:
    n, longest, start = a["long_pauses"], a["longest_pause"], a["start_delay"]
    minutes = max(a["seconds"] / 60, 0.5)
    score = _scale(n / minutes, 3, 0)
    if n:
        note = f"The longest was {longest:.0f} seconds. Short pauses are good; long ones sound lost."
    else:
        note = "No long silences."
    if start >= 5:
        note += f" You took {start:.0f} seconds to start speaking."
    return _row("pauses", "Long pauses", str(n), note, score)


def _voice(a: dict) -> Optional[dict]:
    if a.get("level_db") is None:
        return None
    score, notes = 100, []
    if a["level_db"] < -45:
        score, notes = score - 40, [*notes, "Quite quiet: speak up or move closer to the microphone."]
    if a.get("pitch_range") is not None and a["pitch_range"] < 3.5:
        score, notes = score - 40, [*notes, "Fairly flat tone: stress the word that matters most in each sentence."]
    if (a.get("fade_db") or 0) >= 6:
        score, notes = score - 35, [*notes, "Your voice faded at the end. Land the last sentence as strongly as the first."]
    value = "Strong" if score == 100 else "Good" if score >= 70 else "Needs energy"
    return _row("voice", "Voice energy", value, " ".join(notes) or "Clear, varied and steady to the end.", score)


def _fillers(n: int, words: int) -> dict:
    score = _scale(100 * n / max(words, 1), 10, 2)
    return _row("fillers", "Filler words", str(n),
                "Very few. Nicely done." if score >= 70 else "Pause silently instead of saying “um” or “like”.", score)


def _hedging(n: int, words: int) -> dict:
    score = _scale(100 * n / max(words, 1), 6, 1)
    note = "You sounded sure of your points." if score >= 70 else "Drop the softener and say the point directly."
    return _row("hedging", "Hedging words", str(n), note, score)


def measure(delivery: dict, *, transcript: str, locale: str, wpm: Optional[float], fillers: Optional[int]) -> dict:
    """Everything known about one answer's delivery, before plan limits."""
    visual, voice = delivery.get("visual"), delivery.get("voice")
    words, hedges = len(transcript.split()), find_hedges(transcript, locale)
    rows: list[Optional[dict]] = []
    if visual:
        face = round(visual["face_visible_pct"])
        rows.append(_row("face", "Face in frame", f"{face}%",
                         "Well framed throughout." if face >= 85 else "You moved out of frame at times.",
                         tone="good" if face >= 85 else "fix"))
        # Someone who was barely in frame has no eye line to measure.
        if face >= 30:
            rows += [_eye(visual), _expression(visual), _movement(visual)]
    if wpm is not None:
        rows.append(_pace(wpm))
    if voice:
        rows += [_pauses(voice), _voice(voice)]
    if fillers is not None:
        rows.append(_fillers(_filler_only(hedges, fillers, locale), words))
    rows.append(_hedging(len(hedges), words))
    rows = [r for r in rows if r]
    return {
        "rows": rows,
        "hedges": hedges,
        "score": _score(rows, words, voice["seconds"] if voice else None),
        "moments": timeline([*((visual or {}).get("moments") or []), *((voice or {}).get("moments") or [])]),
    }


def _score(rows: list[dict], words: int, seconds: Optional[float]) -> Optional[int]:
    scored = {r["key"]: r["score"] for r in rows if r["key"] in WEIGHTS and r["score"] is not None}
    if words < MIN_WORDS or (seconds is not None and seconds < MIN_SECONDS) or len(scored) < MIN_PARTS:
        return None
    return round(sum(WEIGHTS[k] * s for k, s in scored.items()) / sum(WEIGHTS[k] for k in scored))


def timeline(moments: list[dict]) -> list[dict]:
    """The moments worth rewatching in your head, in order. Things that happen
    together are one moment: "looked down and went silent"."""
    joined: list[dict] = []
    for m in sorted(moments, key=lambda m: m["at"]):
        last = joined[-1] if joined else None
        if last and m["at"] <= last["at"] + last["seconds"] + MOMENT_JOIN_SECONDS:
            last["seconds"] = round(max(last["at"] + last["seconds"], m["at"] + m["seconds"]) - last["at"], 1)
            if m["kind"] not in last["kinds"]:
                last["kinds"].append(m["kind"])
        else:
            joined.append({"at": m["at"], "seconds": m["seconds"], "kinds": [m["kind"]]})
    longest = sorted(joined, key=lambda m: (-len(m["kinds"]), -m["seconds"]))[:MAX_MOMENTS]
    out = []
    for m in sorted(longest, key=lambda m: m["at"]):
        texts = [MOMENT_TEXT[k] for k in m["kinds"]]
        text = texts[0] if len(texts) == 1 else f"{', '.join(texts[:-1])} and {texts[-1]}"
        out.append({"at": m["at"], "seconds": m["seconds"], "text": f"You {text}"})
    return out


# ---- What each plan sees --------------------------------------------------

FREE_ROWS = ("face", "pace")


def present_delivery(measured: dict, plan: str, *, first_question: bool) -> dict:
    """Free: framing, pace and, on the first question, the one thing most worth
    fixing. Premium: everything measured. Pro: also the score and timeline."""
    rows, paid, pro = measured["rows"], is_paid(plan), plan == "pro"
    shown = rows
    if not paid:
        rest = [r for r in rows if r["key"] not in FREE_ROWS and r["score"] is not None]
        sample = min(rest, key=lambda r: r["score"])["key"] if rest and first_question else None
        shown = [r for r in rows if r["key"] in (*FREE_ROWS, sample)]
    keys = {r["key"] for r in shown}
    return {
        "rows": shown,
        "hedges": measured["hedges"][:3] if "hedging" in keys else [],
        "score": measured["score"] if pro else None,
        "moments": measured["moments"] if pro else [],
        "locked": [r["label"] for r in rows if r["key"] not in keys],
        "locked_pro": [] if pro else [
            label for label, has in (("Delivery score", measured["score"] is not None),
                                     ("Timeline of the key moments", bool(measured["moments"]))) if has
        ],
    }


def delivery_of(answer, locale: str) -> Optional[dict]:
    """Needs the answer's speech_metrics loaded. None if nothing was recorded."""
    if not answer.delivery:
        return None
    speech = answer.speech_metrics
    return measure(
        answer.delivery, transcript=answer.transcript, locale=(speech.language if speech else None) or locale,
        wpm=speech.words_per_minute if speech else None, fillers=speech.filler_word_count if speech else None,
    )


# ---- Trends (Pro) ---------------------------------------------------------

TREND_MEASURES = (
    # key, name in a sentence, unit, smallest change worth mentioning
    ("score", "Your delivery score", "", 5),
    ("eye", "Eyes on the camera", "%", 8),
    ("pauses", "Long pauses per answer", "", 0.5),
    ("hedges", "Hedging words per answer", "", 0.7),
)


def build_trend(answers: list[dict]) -> dict:
    """One point per session, oldest first. Each answer: at, session_id, label
    and the stored `delivery`."""
    sessions: dict[str, dict] = {}
    for a in answers:
        s = sessions.setdefault(a["session_id"], {"at": a["at"], "label": a["label"], "values": {}})
        d, visual, voice = a["delivery"], a["delivery"].get("visual"), a["delivery"].get("voice")
        for key, value in (
            ("score", d.get("score")), ("eye", visual and visual.get("eye_contact_pct")),
            ("pauses", voice and voice.get("long_pauses")), ("hedges", d.get("hedges")),
        ):
            if value is not None:
                s["values"].setdefault(key, []).append(value)
    points = [
        {"at": s["at"].isoformat(), "label": s["label"],
         **{key: round(mean(s["values"][key]), 1) if key in s["values"] else None for key, *_ in TREND_MEASURES}}
        for s in sorted(sessions.values(), key=lambda s: s["at"])
    ][-TREND_SESSIONS:]

    changes = []
    for key, name, unit, smallest in TREND_MEASURES:
        values = [p[key] for p in points if p[key] is not None]
        if len(values) < TREND_MIN_SESSIONS:
            continue
        half = len(values) // 2
        before, after = mean(values[:half]), mean(values[-half:])
        if abs(after - before) < smallest:
            continue
        better = (after > before) == (key in ("score", "eye"))
        nd = 0 if key in ("score", "eye") else 1
        changes.append({
            "tone": "positive" if better else "tip",
            "text": f"{name} {'rose' if after > before else 'fell'} from {before:.{nd}f}{unit} to {after:.{nd}f}{unit} over your last {len(values)} sessions.",
        })
    return {"points": points, "changes": changes, "min_sessions": TREND_MIN_SESSIONS}
