"""
End-to-end checks through the real API and a real Postgres, with the mock
AI. Skipped unless TEST_DATABASE_URL points at a THROWAWAY database that
`alembic upgrade head` has been run on:

    TEST_DATABASE_URL=postgresql://... pytest tests/test_practice_flow.py

It never reads DATABASE_URL, so it can't touch your real data by accident.
"""
import os
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.core.rate_limit import limiter
from app.db.session import get_db, to_async_url
from app.main import app
from app.models.progress import AICache, CandidateProgress
from app.models.user import Subscription, User
from app.schemas.interview import AnswerEvaluationResult
from app.services.ai.base import MockAIService
from app.services.auth.security import create_access_token

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [pytest.mark.asyncio, pytest.mark.skipif(not URL, reason="needs TEST_DATABASE_URL")]
API = "/api/v1"


@pytest.fixture
async def make(monkeypatch):
    """make(plan) -> (client signed in as a new user, that user, db session factory)."""
    engine = create_async_engine(to_async_url(URL), poolclass=NullPool)
    Session = async_sessionmaker(engine, expire_on_commit=False)

    async def db():
        async with Session() as s:
            yield s

    monkeypatch.setattr(settings, "ENVIRONMENT", "test")
    monkeypatch.setattr(limiter, "enabled", False)
    monkeypatch.setitem(app.dependency_overrides, get_db, db)
    clients = []

    async def _make(plan="free", **sub):
        async with Session() as s:
            user = User(email=f"{uuid4()}@example.com", full_name="Test")
            s.add(user)
            await s.flush()
            if plan != "free":
                s.add(Subscription(user_id=user.id, plan=plan, status="active", **sub))
            await s.commit()
        client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test" + API,
            headers={"Authorization": f"Bearer {create_access_token(user.id, 0)}"},
        )
        clients.append(client)
        return client, user, Session

    yield _make
    for c in clients:
        await c.aclose()
    await engine.dispose()


def score_with(monkeypatch, *scores):
    """The mock AI returns these scores, one per answer, then repeats the last."""
    queue = list(scores)

    async def evaluate(self, *a, **kw):
        s = queue.pop(0) if len(queue) > 1 else queue[0]
        return AnswerEvaluationResult(
            score=s, improvements=[f"fix {s}"], strengths=["ok"], suggested_answer="Say [the result].",
            practice_focus="drill", criteria_breakdown={"clarity": s, "structure": s},
        )
    monkeypatch.setattr(MockAIService, "evaluate_answer", evaluate)


async def answer(c, session_id, question_id, text):
    r = await c.post(f"/interviews/{session_id}/answers", json={"question_id": question_id, "transcript": text})
    assert r.status_code == 201, r.text
    return await c.post(f"/interviews/{session_id}/evaluate", json={"answer_id": r.json()["id"]})


async def run_interview(c, texts=("one", "two", "three")):
    s = (await c.post("/interviews", json={"mode": "behavioral"})).json()
    q = s["questions"][0]
    for i, text in enumerate(texts):
        if i:
            q = (await c.post(f"/interviews/{s['id']}/next-question")).json()
        assert (await answer(c, s["id"], q["id"], text)).status_code == 200
    assert (await c.post(f"/interviews/{s['id']}/complete")).status_code == 200
    return s["id"]


async def used(c, key):
    return next(f["used"] for f in (await c.get("/usage")).json()["features"] if f["key"] == key)


async def test_free_gets_three_interviews_then_a_clear_message(make):
    c, *_ = await make()
    for _ in range(3):
        await run_interview(c, ("a",))
    r = await c.post("/interviews", json={})
    assert r.status_code == 429 and "Upgrade to Premium for 20 a month" in r.json()["detail"]


async def test_opening_a_speech_topic_is_free_and_answering_counts_once(make):
    c, *_ = await make()
    s = (await c.post("/speech-practice/start", json={"mode": "pitch", "input_mode": "text"})).json()
    assert (await c.post(f"/speech-practice/{s['session_id']}/shuffle")).status_code == 200
    assert await used(c, "speech_practice") == 0
    await answer(c, s["session_id"], s["question_id"], "first try")
    await answer(c, s["session_id"], s["question_id"], "second try")
    assert await used(c, "speech_practice") == 1
    assert (await c.post(f"/speech-practice/{s['session_id']}/shuffle")).status_code == 409


async def test_a_better_retry_raises_the_session_score(make, monkeypatch):
    score_with(monkeypatch, 4.0, 8.0)
    c, *_ = await make("premium")
    s = (await c.post("/interviews", json={"mode": "behavioral"})).json()
    q = s["questions"][0]["id"]
    await answer(c, s["id"], q, "weak")
    await answer(c, s["id"], q, "strong")
    done = await c.post(f"/interviews/{s['id']}/complete")
    assert done.json()["overall_score"] == 8.0
    report = (await c.get(f"/interviews/{s['id']}/report")).json()
    assert [a["transcript"] for a in report["questions"][0]["attempts"]] == ["weak", "strong"]
    assert (await answer_status(c, s["id"], q)) == 409  # finished sessions stay finished


async def answer_status(c, session_id, question_id):
    return (await c.post(f"/interviews/{session_id}/answers", json={"question_id": question_id, "transcript": "x"})).status_code


async def test_free_feedback_is_locked_after_the_first_question_and_unlocks_on_upgrade(make, monkeypatch):
    score_with(monkeypatch, 6.0)
    c, user, Session = await make()
    sid = await run_interview(c, ("a", "b"))
    report = (await c.get(f"/interviews/{sid}/report")).json()
    first, second = (q["attempts"][0]["evaluation"] for q in report["questions"])
    assert first["suggested_answer"] and second["suggested_answer"] is None and second["locked"]
    async with Session() as s:
        s.add(Subscription(user_id=user.id, plan="premium", status="active"))
        await s.commit()
    report = (await c.get(f"/interviews/{sid}/report")).json()
    assert report["questions"][1]["attempts"][0]["evaluation"]["suggested_answer"]


async def test_failed_scoring_is_reported_and_costs_nothing(make, monkeypatch):
    async def broken(self, *a, **kw):
        return AnswerEvaluationResult()
    monkeypatch.setattr(MockAIService, "evaluate_answer", broken)
    c, *_ = await make()
    s = (await c.post("/speech-practice/start", json={"mode": "pitch", "input_mode": "text"})).json()
    assert (await answer(c, s["session_id"], s["question_id"], "hello")).status_code == 503
    assert await used(c, "speech_practice") == 0


async def test_readiness_needs_three_real_interviews_and_weaknesses_move_on(make, monkeypatch):
    c, *_ = await make("premium")
    score_with(monkeypatch, 9.0)
    s = (await c.post("/speech-practice/start", json={"mode": "pitch", "input_mode": "text"})).json()
    await answer(c, s["session_id"], s["question_id"], "great")
    await c.post(f"/interviews/{s['session_id']}/complete")
    assert (await c.get("/progress")).json()["interview_readiness_pct"] is None  # speech isn't an interview

    seen = []
    for score in (5.0, 6.0, 7.0):
        score_with(monkeypatch, score)
        await run_interview(c)
        p = (await c.get("/progress")).json()
        seen.append((p["interviews_counted"], p["interview_readiness_pct"], p["weakest_areas"][0]))
    assert [x[0] for x in seen] == [1, 2, 3]
    assert seen[0][1] is None and seen[1][1] is None and 60 <= seen[2][1] <= 70
    assert [x[2] for x in seen] == ["fix 5.0", "fix 6.0", "fix 7.0"]
    assert [h["label"] for h in p["history"]] == ["Elevator pitch"] + ["Behavioral interview"] * 3


async def test_finishing_twice_records_progress_once(make):
    c, user, Session = await make()
    sid = await run_interview(c, ("a",))
    await c.post(f"/interviews/{sid}/complete")
    async with Session() as s:
        assert len((await s.execute(select(CandidateProgress).where(CandidateProgress.user_id == user.id))).all()) == 1


async def test_unanswered_sessions_do_not_count_as_activity(make):
    c, *_ = await make()
    await c.post("/speech-practice/start", json={"mode": "pitch"})
    activity = (await c.get("/progress/activity")).json()
    assert activity["totals"]["sessions"] == 0 and activity["totals"]["active_days"] == 0
    assert (await c.get("/interviews")).json() == []


async def test_history_and_deleting_sessions(make):
    c, *_ = await make()
    a, b = await run_interview(c, ("a",)), await run_interview(c, ("b",))
    assert {s["id"] for s in (await c.get("/interviews")).json()} == {a, b}
    assert (await c.delete(f"/interviews/{a}")).status_code == 204
    assert (await c.get(f"/interviews/{a}/report")).status_code == 404
    assert len((await c.get("/progress")).json()["history"]) == 1
    assert (await c.delete("/me/practice-history")).status_code == 204
    assert (await c.get("/interviews")).json() == []
    assert await used(c, "interview_session") == 2  # deleting doesn't hand back allowance


async def test_nobody_can_read_or_delete_someone_elses_session(make):
    a, *_ = await make()
    b, *_ = await make()
    sid = await run_interview(a, ("private",))
    assert (await b.get(f"/interviews/{sid}/report")).status_code == 404
    assert (await b.delete(f"/interviews/{sid}")).status_code == 404
    assert "private" not in (await b.get("/me/export")).text


async def test_export_has_the_answers_but_no_secrets(make):
    c, user, _ = await make()
    await run_interview(c, ("my own words",))
    r = await c.get("/me/export")
    assert "attachment" in r.headers["content-disposition"]
    data = r.json()
    assert data["account"]["email"] == user.email and "hashed_password" not in data["account"]
    assert data["answers"][0]["transcript"] == "my own words" and data["answer_feedback"]


async def test_deleting_the_account_removes_cached_resume_data(make):
    c, user, Session = await make()
    async with Session() as s:
        s.add(AICache(user_id=user.id, cache_key=str(uuid4()), feature="resume_extraction", input_hash="x", result={"name": "x"}, model="m"))
        await s.commit()
    await run_interview(c, ("a",))
    assert (await c.delete("/me")).status_code == 204
    async with Session() as s:
        assert (await s.execute(select(AICache).where(AICache.user_id == user.id))).first() is None
        assert (await s.execute(select(User).where(User.id == user.id))).first() is None


async def test_cancelling_a_paid_plan_keeps_it_until_the_period_ends(make):
    c, *_ = await make("premium", billing_provider="paddle", provider_subscription_id=f"sub_{uuid4()}")
    assert (await c.get("/billing/subscription")).json()["can_cancel"] is True
    body = (await c.post("/billing/cancel")).json()
    assert body["plan"] == "premium" and body["status"] == "canceling" and body["can_cancel"] is False
    assert (await c.post("/billing/cancel")).status_code == 409


async def test_a_subscriber_is_never_sent_to_a_second_checkout(make):
    c, *_ = await make("premium", billing_provider="paddle", provider_subscription_id=f"sub_{uuid4()}")
    url = (await c.post("/billing/checkout", json={"plan": "pro"})).json()["checkout_url"]
    assert url.startswith(settings.frontend_url)
    assert (await c.post("/billing/checkout", json={"plan": "premium"})).status_code == 409


async def test_a_control_question_is_explained_on_paid_plans(make):
    c, *_ = await make("premium")
    s = (await c.post("/interviews", json={"mode": "behavioral"})).json()
    q = s["questions"][0]
    controls = []
    for i in range(6):
        if i:
            q = (await c.post(f"/interviews/{s['id']}/next-question")).json()
        ev = (await answer(c, s["id"], q["id"], f"answer {i}")).json()
        assert bool(ev["claim_check"]) == q["is_control"]
        if q["is_control"]:
            controls.append(i + 1)
            assert q["category"] == "Follow-up" and ev["claim_check"]["prepare"]
    assert controls == [3, 6]
    report = (await c.get(f"/interviews/{s['id']}/report")).json()
    assert [(x["number"], x["checks_number"]) for x in report["claims"]] == [(3, 1), (6, 2)]  # never the same answer twice
    assert report["questions"][2]["checks_number"] == 1 and report["questions"][0]["checks_number"] is None


async def test_free_sees_the_verdict_and_unlocks_the_reasons_by_upgrading(make):
    c, user, Session = await make()
    sid = await run_interview(c)
    report = (await c.get(f"/interviews/{sid}/report")).json()
    ev = report["questions"][2]["attempts"][0]["evaluation"]
    assert ev["claim_check"]["verdict"] == "needs_detail" and ev["claim_check"]["claim"]
    assert not ev["claim_check"]["explanation"] and "claim_check" in ev["locked"]
    assert report["claims"] == [] and "claims" in report["locked"]
    async with Session() as s:
        s.add(Subscription(user_id=user.id, plan="premium", status="active"))
        await s.commit()
    assert (await c.get(f"/interviews/{sid}/report")).json()["claims"][0]["explanation"]


async def test_a_made_up_answer_number_does_not_create_a_control_question(make, monkeypatch):
    from app.schemas.interview import GeneratedQuestion

    async def wrong(self, *a, **kw):
        return GeneratedQuestion(prompt="Q?", category="x", about_answer=9)
    monkeypatch.setattr(MockAIService, "generate_question", wrong)
    c, *_ = await make()
    sid = await run_interview(c)
    assert (await c.get(f"/interviews/{sid}/report")).json()["questions"][2]["checks_number"] is None


async def test_an_interview_counts_only_once_an_answer_is_scored(make, monkeypatch):
    c, *_ = await make()
    working = MockAIService.evaluate_answer

    async def broken(self, *a, **kw):
        return AnswerEvaluationResult()
    monkeypatch.setattr(MockAIService, "evaluate_answer", broken)
    s = (await c.post("/interviews", json={"mode": "hr"})).json()
    q = s["questions"][0]["id"]
    saved = (await c.post(f"/interviews/{s['id']}/answers", json={"question_id": q, "transcript": "my answer"})).json()["id"]
    assert (await c.post(f"/interviews/{s['id']}/evaluate", json={"answer_id": saved})).status_code == 503
    assert await used(c, "interview_session") == 0
    assert (await c.post(f"/interviews/{s['id']}/next-question")).status_code == 409  # no free questions

    # Starting again continues the same one; another style is a new one.
    assert (await c.post("/interviews", json={"mode": "hr", "input_mode": "voice"})).json()["id"] == s["id"]
    assert (await c.post("/interviews", json={"mode": "general"})).json()["id"] != s["id"]

    monkeypatch.setattr(MockAIService, "evaluate_answer", working)
    for _ in range(2):  # the saved answer can be scored later, and is counted once
        assert (await c.post(f"/interviews/{s['id']}/evaluate", json={"answer_id": saved})).status_code == 200
    assert await used(c, "interview_session") == 1
    assert (await c.post("/interviews", json={"mode": "hr"})).json()["id"] != s["id"]


async def test_delivery_is_stored_and_shown_by_plan(make):
    voice = {"seconds": 40, "start_delay": 1, "long_pauses": 2, "longest_pause": 4, "level_db": -25, "fade_db": 0,
             "pitch_range": 6, "moments": [{"at": 12, "seconds": 4, "kind": "pause"}]}
    text = "I think we shipped the whole project on time and maybe saved the team a week of work every single month after that."
    seen = {}
    for plan in ("free", "premium", "pro"):
        c, _, _ = await make(plan)
        s = (await c.post("/interviews", json={"mode": "behavioral", "input_mode": "voice"})).json()
        a = (await c.post(f"/interviews/{s['id']}/answers", json={"question_id": s["questions"][0]["id"], "transcript": text})).json()
        path = f"/interviews/{s['id']}/answers/{a['id']}/delivery"
        r = await c.post(path, json={"voice": voice})
        assert r.status_code == 200, r.text
        report = (await c.get(f"/interviews/{s['id']}/report")).json()
        assert report["questions"][0]["attempts"][0]["delivery"] == r.json()
        assert ((await c.get("/progress/activity")).json()["delivery"] is not None) == (plan == "pro")
        exported = (await c.get("/me/export")).json()["answers"][0]["delivery"]
        assert exported["voice"]["long_pauses"] == 2 and exported["hedges"] == 2
        seen[plan] = r.json()
        stranger, _, _ = await make()
        assert (await stranger.post(path, json={"voice": voice})).status_code == 404
    assert len(seen["free"]["rows"]) == 1 and seen["free"]["locked"]
    assert len(seen["premium"]["rows"]) == 3 and seen["premium"]["moments"] == []
    assert seen["pro"]["score"] is not None and seen["pro"]["moments"][0]["text"] == "You went silent"
