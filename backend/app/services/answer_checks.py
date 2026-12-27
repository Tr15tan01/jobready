"""
Deterministic checks applied to every AI evaluation before it is stored.

The prompt asks the model not to invent facts, to notice wrong-language
answers, and so on. These functions make sure the parts that can be
checked in code are checked in code, whatever the model returned.
Pure functions, no database, no AI call.
"""
import re
from difflib import SequenceMatcher

from app.prompts.answer_evaluation import LANGUAGE_NAMES
from app.schemas.interview import AnswerEvaluationResult, ClaimCheck

WRONG_LANGUAGE_MAX = 3.0
REPEATED_ANSWER_MAX = 5.0
SAME_TEXT_RATIO = 0.85
NUMBER_BLANK = "[your number]"

_NUMBER_WORDS = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
    "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12", "fifteen": "15",
    "twenty": "20", "thirty": "30", "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70",
    "eighty": "80", "ninety": "90", "hundred": "100", "thousand": "1000", "half": "50", "once": "1", "twice": "2",
}
# A figure: optional currency, digits with separators, optional % / k / m.
_FIGURE = re.compile(r"[$€£]?\d+(?:[.,:]\d+)*(?:\s?%|[kKmM]\b)?")
_WORD_PERCENT = re.compile(r"\b(" + "|".join(_NUMBER_WORDS) + r")(?:[\s-](?:" + "|".join(_NUMBER_WORDS) + r"))?\s+per\s?cent\b", re.I)
_BLANK = re.compile(r"\[[^\[\]]{3,}\]")


def _digits(token: str) -> str:
    """'$1,200' and '1200' are the same figure; so are '15%' and '15 %'."""
    return re.sub(r"[^\d.]", "", token.replace(",", "")).strip(".")


def _allowed_figures(source: str) -> set[str]:
    figures = {_digits(m.group()) for m in _FIGURE.finditer(source)}
    figures |= {_NUMBER_WORDS[w] for w in re.findall(r"[a-z]+", source.lower()) if w in _NUMBER_WORDS}
    return figures


def blank_invented_numbers(suggestion: str, source: str) -> str:
    """Replaces every figure in `suggestion` that doesn't appear in `source`
    (the user's answer plus the question) with a blank to fill in. Invented
    metrics are the most convincing and most damaging kind of made-up detail."""
    allowed = _allowed_figures(source)

    def swap_outside_blanks(text: str) -> str:
        def figure(m: re.Match) -> str:
            # "1." / "2)" at the start of a line is list numbering, not a claim.
            line_start = text.rfind("\n", 0, m.start()) + 1
            if not text[line_start:m.start()].strip() and text[m.end():m.end() + 1] in (".", ")"):
                return m.group()
            return m.group() if _digits(m.group()) in allowed else NUMBER_BLANK
        text = _WORD_PERCENT.sub(
            lambda m: m.group() if _NUMBER_WORDS[m.group(1).lower()] in allowed else NUMBER_BLANK, text)
        return _FIGURE.sub(figure, text)

    out, last = [], 0
    for blank in _BLANK.finditer(suggestion):
        out += [swap_outside_blanks(suggestion[last:blank.start()]), blank.group()]
        last = blank.end()
    out.append(swap_outside_blanks(suggestion[last:]))
    return "".join(out)


def _normalise(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower(), flags=re.UNICODE))


def is_same_text(a: str, b: str) -> bool:
    a, b = _normalise(a), _normalise(b)
    if len(a) < 40 or len(b) < 40:  # too short to call a repeat
        return a == b and bool(a)
    matcher = SequenceMatcher(None, a, b, autojunk=False)
    return matcher.real_quick_ratio() >= SAME_TEXT_RATIO and matcher.quick_ratio() >= SAME_TEXT_RATIO \
        and matcher.ratio() >= SAME_TEXT_RATIO


def is_empty_evaluation(result: AnswerEvaluationResult) -> bool:
    """generate_structured() falls back to an all-defaults object when the AI
    output is unusable. Storing that would show the user an unexplained 0/10."""
    return result.score == 0 and not (result.strengths or result.improvements or result.missing_points)


def _is_quote_from(quote: str, text: str) -> bool:
    """Whether `quote` really appears in `text`. Case, punctuation and
    shortening with "..." are fine; different words are not."""
    text = f" {_normalise(text)} "
    parts = [p for p in (_normalise(part) for part in re.split(r"\.{3}|…", quote)) if p]
    return sum(map(len, parts)) >= 6 and all(f" {p} " in text for p in parts)


def verify_claim_check(check: ClaimCheck | None, *, tested: str | None, answer: str) -> ClaimCheck | None:
    """Telling someone they contradicted themselves needs proof. A mismatch
    whose quotes aren't in the two answers becomes "needs detail"."""
    if check is None or not tested or not check.claim.strip():
        return None
    # The advice must not hand them figures they never gave, not even as examples.
    check = check.model_copy(update={"prepare": blank_invented_numbers(check.prepare, f"{tested}\n{answer}")})
    if check.verdict != "mismatch":
        return check.model_copy(update={"first_quote": "", "second_quote": ""})
    if _is_quote_from(check.first_quote, tested) and _is_quote_from(check.second_quote, answer):
        return check
    return ClaimCheck(
        verdict="needs_detail", claim=check.claim, prepare=check.prepare,
        explanation="This answer didn't clearly back up what you said earlier, so an interviewer would probably ask again.",
    )


def finalize_evaluation(
    result: AnswerEvaluationResult, *, question: str, answer: str, locale: str, tested: str | None = None,
    other_answers: list[tuple[int, str]] = (), earlier_suggestions: list[str] = (),
) -> AnswerEvaluationResult:
    """`other_answers` are (question number, transcript) for the OTHER
    questions in this session; retries of the same question are expected to
    overlap and must not be passed in. `tested` is the earlier answer a
    control question is about."""
    score = max(0.0, min(10.0, result.score))
    notes: list[str] = []

    if not result.answer_language_ok:
        language = LANGUAGE_NAMES.get(locale, locale)
        score = min(score, WRONG_LANGUAGE_MAX)
        result = result.model_copy(update={"improvements": [i for i in result.improvements if language not in i]})
        notes.append(f"Answer in {language}: the question was asked in {language}, and an interviewer would expect a reply in the same language.")

    repeated = next((n for n, text in other_answers if is_same_text(answer, text)), None)
    if repeated is not None:
        score = min(score, REPEATED_ANSWER_MAX)
        notes.append(f"You already gave this answer to question {repeated}. Interviewers notice repeats, so use a different example here.")

    if _BLANK.search(answer):
        notes.append("Your answer still contains [blanks]. Replace them with your own real details.")
    elif any(is_same_text(answer, s) for s in earlier_suggestions):
        notes.append("This is almost word for word the suggested version. Say it in your own words, and make sure every detail is true for you.")

    suggestion = (result.suggested_answer or "").strip()
    if suggestion:
        suggestion = blank_invented_numbers(suggestion, f"{question}\n{answer}")

    return result.model_copy(update={
        "score": round(score, 1),
        "improvements": notes + result.improvements,
        "suggested_answer": suggestion or None,
        # An answer in another language says nothing about the claim.
        "claim_check": verify_claim_check(result.claim_check, tested=tested, answer=answer) if result.answer_language_ok else None,
        "language_notes": [n for n in result.language_notes if n.strip()][:3],
        "criteria_breakdown": {
            k: round(max(0.0, min(10.0, v)), 1) for k, v in result.criteria_breakdown.items()
        },
    })
