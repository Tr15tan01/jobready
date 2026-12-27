from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest

from app.models.interview import AnswerEvaluation, InterviewAnswer, InterviewQuestion, InterviewSession
from app.prompts.interview_question import THEMES, build_question_prompt, pick_theme
from app.services.session_report import build_report, readiness, score_session

T0 = datetime(2026, 12, 1, tzinfo=timezone.utc)


def attempt(score, minute=0, **ev):
    evaluation = AnswerEvaluation(
        score=score, strengths=[f"good {score}"], improvements=[f"fix {score}"], missing_points=[],
        suggested_answer="better", practice_focus=f"drill {score}", language_notes=["a → b"],
        criteria_breakdown=ev.get("criteria", {"clarity": score, "structure": score - 1}),
    )
    return InterviewAnswer(id=uuid4(), transcript=f"answer {score}", input_mode="text",
                           created_at=T0 + timedelta(minutes=minute), evaluation=evaluation)


def session(*questions):
    return InterviewSession(
        id=uuid4(), mode="behavioral", session_type="interview", status="completed", created_at=T0,
        questions=[InterviewQuestion(id=uuid4(), order_index=i, prompt=f"Q{i + 1}", answers=list(a)) for i, a in enumerate(questions)],
    )


def test_a_better_retry_counts_and_a_worse_one_does_not_hurt():
    assert score_session(session([attempt(4), attempt(8, 1)], [attempt(6)]))["overall"] == 7.0
    assert score_session(session([attempt(8), attempt(4, 1)], [attempt(6)]))["overall"] == 7.0


def test_report_lists_every_attempt_and_the_top_weaknesses():
    r = build_report(session([attempt(4), attempt(8, 1)], [attempt(5)], []), "premium")
    assert [q["number"] for q in r["questions"]] == [1, 2]  # the unanswered question is left out
    assert len(r["questions"][0]["attempts"]) == 2 and r["questions"][0]["best_score"] == 8
    assert r["weaknesses"][0]["title"] == "Structure"
    assert r["weaknesses"][0]["detail"] == "fix 5"  # from the answer that did worst on it
    assert r["next_exercise"] == "drill 5"
    assert not r["locked"]


def test_free_report_is_useful_but_leaves_a_reason_to_upgrade():
    r = build_report(session([attempt(4)], [attempt(5)]), "free")
    assert len(r["weaknesses"]) == 1 and r["locked_weaknesses"] == 1
    assert r["next_exercise"] is None and set(r["locked"]) == {"criteria", "next_exercise"}
    first, second = (q["attempts"][0]["evaluation"] for q in r["questions"])
    assert first["suggested_answer"] and not first["locked"]  # one full sample per session
    assert second["suggested_answer"] is None and "suggested_answer" in second["locked"]
    assert second["score"] == 5 and second["improvements"]  # the basics are never locked


@pytest.mark.parametrize("scores,expected", [([9.0], None), ([9.0, 9.0], None), ([6.0, 6.0, 6.0], 60)])
def test_readiness_needs_several_sessions(scores, expected):
    assert readiness(scores) == expected


def test_readiness_is_not_the_last_score_times_ten():
    after_one_bad_day = readiness([3.0, 8.0, 8.0, 8.0, 8.0])
    assert 30 < after_one_bad_day < 80


def test_questions_rotate_through_different_themes():
    for mode, themes in THEMES.items():
        picked = [pick_theme(mode, i, seed=12345) for i in range(min(8, len(themes)))]
        assert len(set(picked)) == len(picked), mode


def test_question_prompt_carries_the_whole_history_and_the_custom_topic():
    qa = [{"question": f"Question number {i}", "answer": "x"} for i in range(7)]
    prompt = build_question_prompt(
        mode="custom", difficulty="medium", job_title=None, job_requirements=None, candidate_summary=None,
        previous_qa=qa, custom_topic="Kubernetes networking", locale="en",
    )
    assert all(q["question"] in prompt for q in qa) and "Kubernetes networking" in prompt
