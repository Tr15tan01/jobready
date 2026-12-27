"""Control questions: who gets asked, and what we're allowed to conclude."""
import pytest

from app.prompts.answer_evaluation import build_evaluation_prompt
from app.prompts.interview_question import (
    build_question_prompt, control_questions_in, is_control_turn, testable_answers as candidates_for,
)
from app.schemas.interview import AnswerEvaluationResult, ClaimCheck, GeneratedQuestion
from app.services.answer_checks import finalize_evaluation, verify_claim_check
from app.services.usage import session_caps

EARLIER = "I led the project from the start, and we cut reporting time by 40%."
LATER = "I joined halfway through, so I'm not sure how it was measured."


def ask(previous):
    return build_question_prompt(
        mode="behavioral", difficulty="medium", job_title=None, job_requirements=None, candidate_summary=None,
        previous_qa=previous, custom_topic=None, locale="en",
    )


def mismatch(first="I led the project from the start", second="I joined halfway through"):
    return ClaimCheck(verdict="mismatch", claim="You led the project", explanation="These don't fit.",
                      prepare="Say when you joined.", first_quote=first, second_quote=second)


def test_longer_interviews_get_more_control_questions():
    assert [control_questions_in(session_caps(p)["max_questions"]) for p in ("free", "premium", "pro")] == [1, 2, 3]


def test_a_control_question_offers_only_untested_answers():
    qa = [{"question": f"Q{i}", "answer": f"answer number {i}", "closed": i in (1, 3)} for i in range(1, 6)]
    assert is_control_turn(5) and candidates_for(qa) == [2, 4, 5]
    prompt = ask(qa)
    assert "CONTROL question" in prompt and "answer number 2" in prompt and "answer number 3" not in prompt
    assert "CONTROL question" not in ask(qa[:4])


def test_with_nothing_left_to_test_an_ordinary_question_is_asked():
    assert "CONTROL question" not in ask([{"question": "Q", "answer": "a", "closed": True}] * 2)


def test_only_control_questions_are_claim_checked():
    base = dict(mode="behavioral", question="How?", answer=LATER, locale="en")
    assert "claim_check" not in build_evaluation_prompt(**base)
    prompt = build_evaluation_prompt(**base, tested={"question": "Q {odd} braces", "answer": EARLIER + " {x}"})
    assert EARLIER in prompt and '"claim_check"' in prompt and "Never say or suggest the" in prompt


def test_a_contradiction_needs_real_quotes_from_both_answers():
    ok = verify_claim_check(mismatch(), tested=EARLIER, answer=LATER)
    assert ok.verdict == "mismatch"
    ok = verify_claim_check(mismatch(first="i led the project ... cut reporting time"), tested=EARLIER, answer=LATER)
    assert ok.verdict == "mismatch"


@pytest.mark.parametrize("quotes", [
    {"first": "I managed forty people"}, {"second": "I was never there"}, {"first": ""}, {"second": "I"}, {"first": "..."},
    {"first": LATER, "second": EARLIER},  # the right words, but from the wrong answers
])
def test_an_unproven_contradiction_is_never_shown(quotes):
    check = verify_claim_check(mismatch(**quotes), tested=EARLIER, answer=LATER)
    assert check.verdict == "needs_detail" and "don't fit" not in check.explanation and not check.first_quote


def test_the_claim_check_never_changes_the_score():
    result = AnswerEvaluationResult(score=7.5, strengths=["x"], claim_check=mismatch())
    out = finalize_evaluation(result, question="How?", answer=LATER, locale="en", tested=EARLIER)
    assert out.score == 7.5 and out.claim_check.verdict == "mismatch"


def test_no_check_for_ordinary_questions_or_another_language():
    result = AnswerEvaluationResult(score=7, strengths=["x"], claim_check=mismatch())
    assert finalize_evaluation(result, question="Q", answer=LATER, locale="en").claim_check is None
    spanish = result.model_copy(update={"answer_language_ok": False})
    assert finalize_evaluation(spanish, question="Q", answer=LATER, locale="en", tested=EARLIER).claim_check is None


def test_malformed_ai_output_costs_neither_the_question_nor_the_score():
    assert GeneratedQuestion.model_validate({"prompt": "Q", "about_answer": "none"}).about_answer is None
    assert GeneratedQuestion.model_validate({"prompt": "Q", "about_answer": "2"}).about_answer == 2
    for bad in ("holds_up", {"verdict": "liar", "claim": "x"}, {"verdict": None}, []):
        r = AnswerEvaluationResult.model_validate({"score": 6, "claim_check": bad})
        assert r.score == 6 and r.claim_check is None
    r = AnswerEvaluationResult.model_validate({"claim_check": {"verdict": "holds_up", "claim": "c", "first_quote": None}})
    assert r.claim_check.verdict == "holds_up"


def test_the_advice_never_supplies_numbers():
    check = ClaimCheck(verdict="needs_detail", claim="c", prepare="Say 'from 7 hours to 4 hours', not 40%.")
    prepare = verify_claim_check(check, tested=EARLIER, answer=LATER).prepare
    assert "7" not in prepare and "4 hours" not in prepare and "40%" in prepare
