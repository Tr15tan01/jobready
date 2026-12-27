"""
Turns a session's stored evaluations into things worth reading: the final
report, and the readiness scores on the dashboard.

Pure functions, no database and no AI call: everything here is derived from
feedback that already exists, so reports are free to open as often as the
user likes.
"""
from collections import defaultdict
from statistics import mean
from typing import Iterable, Optional

from app.models.interview import AnswerEvaluation, InterviewSession
from app.services.delivery import delivery_of, present_delivery
from app.services.progress_analytics import type_label
from app.services.usage import is_paid

# Readiness is only shown once there's enough evidence for it.
READINESS_MIN_SESSIONS = 3
READINESS_WINDOW = 5
# An interview abandoned after one answer says little about readiness.
READINESS_MIN_ANSWERS = 3

GOOD_ENOUGH = 8.5  # criteria at or above this aren't called a weakness
TECHNICAL_KEYS = ("correctness", "depth", "reasoning", "practical_knowledge")


def criterion_label(key: str) -> str:
    return key.replace("_", " ").strip().capitalize()


# ---- What each plan sees --------------------------------------------------

def present_evaluation(ev: AnswerEvaluation, plan: str, *, first_question: bool) -> dict:
    """The evaluation as this plan sees it. Everything is stored for everyone,
    so upgrading unlocks past feedback too. Free gets the score, strengths and
    improvements on every answer, plus one full sample per session (the first
    question) to show what the paid feedback looks like."""
    out = {
        "score": ev.score, "strengths": ev.strengths or [], "improvements": ev.improvements or [],
        "missing_points": ev.missing_points or [], "suggested_answer": ev.suggested_answer,
        "practice_focus": ev.practice_focus, "language_notes": ev.language_notes or [],
        "criteria_breakdown": ev.criteria_breakdown or {}, "claim_check": ev.claim_check, "locked": [],
    }
    if is_paid(plan) or first_question:
        return out
    if ev.claim_check:  # Free sees the claim and the verdict, not the reasons
        out["claim_check"] = {k: ev.claim_check.get(k) for k in ("verdict", "claim")}
        out["locked"].append("claim_check")
    for key, empty in (("suggested_answer", None), ("criteria_breakdown", {}), ("language_notes", [])):
        if out[key]:
            out["locked"].append(key)
            out[key] = empty
    return out


# ---- Session scores -------------------------------------------------------

def _best(session: InterviewSession) -> list[AnswerEvaluation]:
    """The best attempt at each answered question."""
    return [q.best_answer.evaluation for q in session.questions if q.best_answer]


def _criteria_averages(evaluations: Iterable[AnswerEvaluation]) -> dict[str, float]:
    values: dict[str, list[float]] = defaultdict(list)
    for ev in evaluations:
        for key, value in (ev.criteria_breakdown or {}).items():
            values[key].append(value)
    return {k: round(mean(v), 1) for k, v in values.items()}


def score_session(session: InterviewSession) -> dict[str, Optional[float]]:
    evs = _best(session)
    if not evs:
        return {"overall": None, "communication": None, "structure": None, "technical": None}
    criteria = _criteria_averages(evs)
    technical = [criteria[k] for k in TECHNICAL_KEYS if k in criteria]
    return {
        "overall": round(mean(ev.score for ev in evs), 1),
        "communication": criteria.get("clarity"),
        "structure": criteria.get("structure"),
        "technical": round(mean(technical), 1) if technical else None,
    }


def find_weaknesses(session: InterviewSession, limit: int = 3) -> list[dict]:
    """What held the score back, worst first: the lowest-scoring criteria,
    each illustrated with the improvement from the answer that did worst on it."""
    evs = _best(session)
    averages = _criteria_averages(evs)
    out: list[dict] = []
    used: set[str] = set()

    def advice(candidates: Iterable[AnswerEvaluation]) -> Optional[str]:
        for ev in candidates:
            for text in (ev.improvements or []) + (ev.missing_points or []):
                if text not in used:
                    used.add(text)
                    return text
        return None

    for key, average in sorted(averages.items(), key=lambda kv: kv[1]):
        if len(out) == limit or average >= GOOD_ENOUGH:
            break
        text = advice(sorted(evs, key=lambda ev: (ev.criteria_breakdown or {}).get(key, 11)))
        if text:
            out.append({"title": criterion_label(key), "detail": text, "score": average})
    # Older answers may have no breakdown: fall back to the weakest answers.
    while not averages and len(out) < limit:
        text = advice(sorted(evs, key=lambda ev: ev.score))
        if not text:
            break
        out.append({"title": "Improve this", "detail": text, "score": None})
    return out


def summarize_session(session: InterviewSession) -> dict:
    return {
        "id": session.id, "session_type": session.session_type, "mode": session.mode,
        "label": type_label(session.session_type, session.mode), "status": session.status,
        "created_at": session.created_at,
        "overall_score": session.overall_score if session.overall_score is not None else score_session(session)["overall"],
        "answered": sum(1 for q in session.questions if q.answers),
    }


def _claims(session: InterviewSession, numbers: dict) -> list[dict]:
    """Every claim a control question tested, weakest first. Uses the best
    attempt, so practicing the answer again can only help."""
    order = {"mismatch": 0, "needs_detail": 1, "holds_up": 2}
    out = [
        {**q.best_answer.evaluation.claim_check, "number": numbers[q.id],
         "checks_number": numbers.get(q.generated_from_answer_id)}
        for q in session.questions if q.is_control and q.best_answer and q.best_answer.evaluation.claim_check
    ]
    return sorted(out, key=lambda c: order.get(c["verdict"], 1))


def build_report(session: InterviewSession, plan: str) -> dict:
    """Needs questions -> answers -> evaluation and speech_metrics loaded."""
    paid = is_paid(plan)
    # Question numbers by question id and by the id of each of its answers.
    numbers = {}
    for n, q in enumerate((q for q in session.questions if q.answers), 1):
        numbers |= {q.id: n, **{a.id: n for a in q.answers}}
    questions = []
    for i, q in enumerate(q for q in session.questions if q.answers):
        attempts = []
        for a in q.answers:
            speech = a.speech_metrics
            delivery = delivery_of(a, "en")
            attempts.append({
                "id": a.id, "transcript": a.transcript, "input_mode": a.input_mode, "created_at": a.created_at,
                "words_per_minute": speech.words_per_minute if speech else None,
                "filler_word_count": speech.filler_word_count if speech and paid else None,
                "delivery": present_delivery(delivery, plan, first_question=q.order_index == 0) if delivery else None,
                "evaluation": present_evaluation(a.evaluation, plan, first_question=q.order_index == 0) if a.evaluation else None,
            })
        questions.append({
            "number": i + 1, "prompt": q.prompt, "category": q.category, "attempts": attempts,
            "best_score": q.best_answer.evaluation.score if q.best_answer else None,
            "checks_number": numbers.get(q.generated_from_answer_id) if q.is_control else None,
        })

    evs = sorted(_best(session), key=lambda ev: -ev.score)
    weaknesses = find_weaknesses(session)
    shown = weaknesses if paid else weaknesses[:1]
    strengths: list[str] = []
    for ev in evs:  # one from each of the best answers, for variety
        strengths += [s for s in (ev.strengths or [])[:1] if s not in strengths]
    next_exercise = next((ev.practice_focus for ev in reversed(evs) if ev.practice_focus), None)
    criteria = [
        {"title": criterion_label(k), "detail": "", "score": v}
        for k, v in sorted(_criteria_averages(evs).items(), key=lambda kv: kv[1])
    ]
    claims = _claims(session, numbers)
    locked = [] if paid else [
        k for k, v in (("criteria", criteria), ("next_exercise", next_exercise), ("claims", claims)) if v
    ]
    return {
        **summarize_session(session),
        "questions": questions,
        "strengths": strengths[:3],
        "weaknesses": shown,
        "locked_weaknesses": len(weaknesses) - len(shown),
        "next_exercise": next_exercise if paid else None,
        "criteria": criteria if paid else [],
        "claims": claims if paid else [],
        "locked": locked,
    }


# ---- Readiness ------------------------------------------------------------

def readiness(scores_newest_first: list[float]) -> Optional[float]:
    """0-100 from the last few sessions, the most recent weighing most. None
    until there are enough: one good answer is not "90% ready"."""
    recent = scores_newest_first[:READINESS_WINDOW]
    if len(recent) < READINESS_MIN_SESSIONS:
        return None
    weights = range(READINESS_WINDOW, READINESS_WINDOW - len(recent), -1)
    return round(sum(s * w for s, w in zip(recent, weights)) / sum(weights) * 10, 0)
