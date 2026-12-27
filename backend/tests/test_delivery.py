from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.schemas.speech import DeliveryIn, DeliveryOut
from app.services.delivery import build_trend, find_hedges, measure, present_delivery, timeline

STEADY_TEXT = "I led the launch with four engineers. We cut the release time from ten days to three and kept every customer. " * 2
VISUAL = {"face_visible_pct": 96, "eye_contact_pct": 82, "head_movement_score": 20, "smile_pct": 12,
          "smiled_at_start": True, "frown_pct": 3, "expression_range": 40, "moments": []}
VOICE = {"seconds": 60, "start_delay": 1, "long_pauses": 0, "longest_pause": 0.9, "level_db": -24,
         "fade_db": 1, "pitch_range": 7, "moments": []}


def run(text=STEADY_TEXT, visual=None, voice=None, wpm=140, fillers=0):
    return measure({"visual": {**VISUAL, **(visual or {})}, "voice": {**VOICE, **(voice or {})}},
                   transcript=text, locale="en", wpm=wpm, fillers=fillers)


def row(m, key):
    return next(r for r in m["rows"] if r["key"] == key)


def test_a_strong_delivery_scores_high_and_each_problem_costs_points():
    best = run()["score"]
    assert best == 100
    for worse in (
        run(visual={"eye_contact_pct": 35}), run(voice={"long_pauses": 3, "longest_pause": 6}),
        run(voice={"pitch_range": 1.5}), run(wpm=210), run(fillers=6),
        run(text=STEADY_TEXT + "I think maybe it probably sort of worked, I guess."),
    ):
        assert worse["score"] < best


def test_expression_is_shown_but_never_scored():
    blank = run(visual={"smile_pct": 0, "smiled_at_start": False, "frown_pct": 90, "expression_range": 0})
    assert row(blank, "expression")["score"] is None and row(blank, "expression")["tone"] == "info"
    assert blank["score"] == run()["score"]


def test_too_little_speech_gets_no_score():
    assert run(text="Yes, I did.")["score"] is None
    assert run(voice={"seconds": 4})["score"] is None


def test_hedges_quote_the_users_own_words():
    text = "So I think we did fine. Maybe the team was happy."
    hedges = find_hedges(text, "en")
    assert [h["phrase"] for h in hedges] == ["I think", "Maybe"]
    assert all(h["quote"] in " ".join(text.split()) for h in hedges)
    assert [h["quote"] for h in hedges] == ["So I think we did fine.", "Maybe the team was happy."]
    assert find_hedges("Thinking about maybes is fine", "en") == []


def test_kind_of_counts_once_not_as_filler_and_hedge():
    m = run(text="It was kind of hard " + STEADY_TEXT, fillers=1)
    assert row(m, "fillers")["value"] == "0" and row(m, "hedging")["value"] == "1"


def test_someone_out_of_frame_gets_no_eye_line_verdict():
    m = run(visual={"face_visible_pct": 5, "eye_contact_pct": 0})
    assert {r["key"] for r in m["rows"]}.isdisjoint({"eye", "expression"})


def test_timeline_joins_what_happens_together():
    t = timeline([
        {"at": 42, "seconds": 3, "kind": "down"}, {"at": 43, "seconds": 4, "kind": "pause"},
        {"at": 10, "seconds": 1, "kind": "side"}, {"at": 48.5, "seconds": 2, "kind": "out_of_frame"},
    ])
    assert t == [
        {"at": 10, "seconds": 1, "text": "You looked to the side"},
        {"at": 42, "seconds": 5, "text": "You looked down and went silent"},
        {"at": 48.5, "seconds": 2, "text": "You left the frame"},  # over a second later: its own moment
    ]


def test_what_each_plan_sees():
    m = run(visual={"eye_contact_pct": 30, "moments": [{"at": 5, "seconds": 2, "kind": "down"}]})
    free, later = (present_delivery(m, "free", first_question=f) for f in (True, False))
    premium, pro = (present_delivery(m, p, first_question=False) for p in ("premium", "pro"))
    for out in (free, later, premium, pro):
        DeliveryOut.model_validate(out)
    assert [r["key"] for r in free["rows"]] == ["face", "eye", "pace"]  # the weakest is the sample
    assert [r["key"] for r in later["rows"]] == ["face", "pace"]
    assert free["score"] is None and free["moments"] == [] and "Voice energy" in free["locked"]
    assert len(premium["rows"]) == len(m["rows"]) and premium["locked"] == []
    assert premium["score"] is None and premium["moments"] == [] and len(premium["locked_pro"]) == 2
    assert pro["score"] == m["score"] and len(pro["moments"]) == 1 and pro["locked_pro"] == []


def test_wording_never_claims_to_know_feelings():
    worst = run(text="Um I think maybe " * 10, wpm=230, fillers=20,
                visual={"eye_contact_pct": 0, "smile_pct": 0, "smiled_at_start": False, "frown_pct": 99, "expression_range": 0,
                        "moments": [{"at": 1, "seconds": 9, "kind": "up"}]},
                voice={"long_pauses": 9, "longest_pause": 12, "level_db": -60, "fade_db": 9, "pitch_range": 0, "start_delay": 9})
    text = str(worst).lower()
    assert not [w for w in ("nervous", "anxious", "lying", "honest", "emotion", "stress level", "confident") if w in text]


def test_trend_compares_early_and_late_sessions():
    t0 = datetime(2026, 12, 1, tzinfo=timezone.utc)

    def a(i, eye):
        return {"at": t0 + timedelta(days=i), "session_id": str(i), "label": "HR interview",
                "delivery": {"visual": {"eye_contact_pct": eye}, "voice": None, "score": None, "hedges": 1}}
    t = build_trend([a(i, e) for i, e in enumerate((46, 50, 48, 70, 72, 71))])
    assert [c["text"] for c in t["changes"]] == ["Eyes on the camera rose from 48% to 71% over your last 6 sessions."]
    assert t["changes"][0]["tone"] == "positive" and len(t["points"]) == 6
    assert build_trend([a(0, 40), a(1, 90)])["changes"] == []  # two sessions aren't a trend


@pytest.mark.parametrize("bad", [
    {"visual": {**VISUAL, "eye_contact_pct": 140}},
    {"voice": {**VOICE, "long_pauses": -1}},
    {"visual": {**VISUAL, "moments": [{"at": 1, "seconds": 1, "kind": "<script>"}]}},
    {"voice": {**VOICE, "moments": [{"at": 1, "seconds": 1, "kind": "pause"}] * 61}},
])
def test_impossible_numbers_from_the_browser_are_refused(bad):
    with pytest.raises(ValidationError):
        DeliveryIn.model_validate(bad)
