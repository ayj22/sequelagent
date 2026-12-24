import sqlite3
import stat
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from analyst import agent, api, usage, warehouse
from analyst.usage_sample import sample_events
from conftest import FakeModel

APP = str(Path(__file__).resolve().parent.parent / "analyst" / "app.py")


def answer(question="Net revenue", status="answered", **extra):
    return agent.Answer(question=question, status=status, attempts=1, seconds=1.5, input_tokens=100, output_tokens=20, **extra)


@pytest.mark.parametrize("typed, kept", [
    ("orders for jane.doe+shop@example.co.uk", "orders for [email]"),
    ("call (857) 555-0142 about returns", "call [number] about returns"),
    ("call +1 857.555.0142", "call [number]"),
    ("card 4111 1111 1111 1111 refunds", "card [number] refunds"),
    ("id 123-45-6789", "id [number]"),
    ("account 998877665544", "account [number]"),
    ("revenue from 2026-07-01 to 2026-09-30 for size 10", "revenue from 2026-07-01 to 2026-09-30 for size 10"),
    ("top 5 stores over $250000 in 2026", "top 5 stores over $250000 in 2026"),
])
def test_recognisable_personal_details_are_removed(typed, kept):
    assert usage.redact(typed) == kept


def test_nothing_personal_reaches_the_file(usage_log):
    asked = answer("email me at a@b.com", sql="SELECT 1 WHERE 'a@b.com' = 'x'")
    event_id = usage.record(asked, "s", "app", "m")
    assert usage.rate(event_id, False, "Other", "my number is 857-555-0142")
    raw = usage_log.read_bytes()
    assert b"a@b.com" not in raw and b"555-0142" not in raw
    assert stat.S_IMODE(usage_log.stat().st_mode) == 0o600


def test_feedback_replaces_earlier_feedback(usage_log):
    event_id = usage.record(answer(), "s", "app", "m")
    assert usage.rate(event_id, False, "Wrong numbers", "off by one")
    assert usage.rate(event_id, True, "Wrong numbers", "ignored")
    saved = usage.events()[0]
    assert (saved["helpful"], saved["reason"], saved["comment"]) == (1, None, "")
    assert not usage.rate("0" * 32, True)
    with pytest.raises(ValueError):
        usage.rate(event_id, False, "made up")


def test_questions_that_never_reached_the_model_are_not_logged():
    assert usage.record(agent.Answer(question="", status="failed"), "s", "app", "m") is None
    assert usage.events() == []


def test_logging_can_be_switched_off(monkeypatch):
    monkeypatch.setenv("SEQUELAGENT_USAGE_LOG", "off")
    assert usage.record(answer(), "s", "app", "m") is None and usage.events() == []


def test_a_log_that_cannot_be_written_never_raises(monkeypatch, tmp_path):
    blocker = tmp_path / "a-file"
    blocker.write_text("not a folder")
    monkeypatch.setenv("SEQUELAGENT_USAGE_DB", str(blocker / "usage.db"))
    assert usage.record(answer(), "s", "app", "m") is None
    assert usage.rate("0" * 32, True) is False


def test_a_locked_log_never_raises(usage_log, monkeypatch):
    usage.record(answer(), "s", "app", "m")
    real = sqlite3.connect
    monkeypatch.setattr(usage.sqlite3, "connect", lambda *a, **k: real(*a, timeout=0.05))
    holder = real(usage_log)
    holder.execute("BEGIN EXCLUSIVE")
    try:
        assert usage.record(answer(), "s", "app", "m") is None
    finally:
        holder.close()


def test_summary_follows_the_definitions():
    ids = [usage.record(answer(status=s, follow_up=f), session, "app", "m", datetime(2026, 11, d, tzinfo=timezone.utc))
           for s, f, session, d in [("answered", False, "a", 2), ("answered", True, "a", 3), ("refused", False, "b", 10),
                                    ("failed", False, "c", 11)]]
    usage.rate(ids[0], True)
    usage.rate(ids[1], False, "Wrong numbers")
    s = usage.summary(usage.events(), 2.0, 10.0)
    assert (s["questions"], s["answer_rate"], s["safely_stopped"], s["follow_up_share"], s["sessions"]) == (4, 50.0, 1, 25.0, 3)
    assert (s["rated"], s["helpful_rate"], s["median_seconds"]) == (2, 50.0, 1.5)
    assert s["cost"] == pytest.approx((400 * 2 + 80 * 10) / 1e6)
    assert s["by_week"] == [(date(2026, 11, 2), 2), (date(2026, 11, 9), 2)]
    assert dict(s["reasons"]) == {"Wrong numbers": 1}
    assert [e["event_id"] for e in s["attention"]] == [ids[3], ids[2], ids[1]]


def test_summary_of_nothing_has_no_rates():
    s = usage.summary([])
    assert s["questions"] == 0 and s["answer_rate"] is None and s["helpful_rate"] is None and s["cost"] is None


@pytest.mark.parametrize("value, expected", [("2.5", 2.5), ("0", 0.0), ("", None), ("abc", None), ("-1", None), ("nan", None), ("inf", None)])
def test_prices_are_used_only_when_sensible(value, expected, monkeypatch):
    monkeypatch.setenv("SEQUELAGENT_PRICE_IN", value)
    assert usage.prices()[0] == expected


def test_period_counts_today():
    items = [{"asked_at": "2026-11-20T10:00:00"}, {"asked_at": "2026-11-27T10:00:00"}, {"asked_at": "2026-11-21T10:00:00"}]
    assert len(usage.within(items, 7, date(2026, 11, 27))) == 2 and len(usage.within(items, None, date(2026, 11, 27))) == 3


def test_export_has_fixed_columns():
    usage.record(answer(), "s", "app", "m")
    row = usage.export_rows(usage.events())[0]
    assert list(row) == usage.EXPORT_COLUMNS and row["agent"] == "SequelAgent" and "sql" not in row


def test_sample_usage_is_repeatable_labelled_and_complete():
    today = date(2026, 11, 27)
    first = sample_events(today)
    assert first == sample_events(today) and len(first) > 200
    assert {e["source"] for e in first} == {"sample"}
    assert all(set(usage.EXPORT_COLUMNS) - {"agent"} <= set(e) for e in first)
    s = usage.summary(first)
    assert 70 < s["answer_rate"] < 100 and s["rated"] and s["reasons"] and s["attention"]
    from analyst.usage_sample import UNSAFE
    assert all(e["question"] in UNSAFE for e in first if e["status"] == "blocked")      # ordinary questions are never "blocked"
    assert not any(e["helpful"] == 1 for e in first if e["status"] != "answered")


def test_api_logs_questions_and_takes_feedback(db, monkeypatch):
    monkeypatch.setattr(warehouse, "DB_PATH", db)
    monkeypatch.setattr(api, "load_env", lambda: None)
    api.app.dependency_overrides[api.get_model] = lambda: FakeModel("CANNOT_ANSWER: no")
    try:
        client = TestClient(api.app, base_url="http://localhost")
        event_id = client.post("/ask", json={"question": "q", "session": "abc"}).json()["event_id"]
        assert usage.events()[0]["source"] == "api"
        assert client.post("/feedback", json={"event_id": event_id, "helpful": False, "reason": "Other"}).status_code == 200
        assert client.post("/feedback", json={"event_id": "0" * 32, "helpful": True}).status_code == 404
        assert client.post("/feedback", json={"event_id": event_id, "helpful": False, "reason": "nope"}).status_code == 422
        monkeypatch.setenv("SEQUELAGENT_API_TOKEN", "s3cret")
        assert client.post("/feedback", json={"event_id": event_id, "helpful": True}).status_code == 401
    finally:
        api.app.dependency_overrides.clear()


def adoption_screen():
    from analyst import adoption_view
    adoption_view.render()


def test_adoption_page_shows_labelled_sample_data_before_any_use():
    screen = AppTest.from_function(adoption_screen, default_timeout=30).run()
    assert not screen.exception, [e.value for e in screen.exception]
    assert "Sample data" in screen.info[0].value and len(screen.dataframe) == 1


def test_adoption_page_shows_real_use_without_the_sample_label():
    event_id = usage.record(answer("What sold?", "refused"), "s", "app", "m")
    usage.rate(event_id, False, "Missing data", "=HYPERLINK(1)")
    screen = AppTest.from_function(adoption_screen, default_timeout=30).run()
    assert not screen.exception, [e.value for e in screen.exception]
    assert not screen.info and list(screen.dataframe[0].value["Question"]) == ["What sold?"]


def test_adoption_page_copes_with_a_damaged_log(usage_log):
    usage_log.write_bytes(b"not a database" * 200)
    screen = AppTest.from_function(adoption_screen, default_timeout=30).run()
    assert not screen.exception and "could not be read" in screen.error[0].value
    assert usage.record(answer(), "s", "app", "m") is None


def test_adoption_page_copes_with_an_empty_period():
    screen = AppTest.from_function(adoption_screen, default_timeout=30).run()
    screen.radio[0].set_value("Your usage").run()
    assert not screen.exception and not screen.dataframe


def test_a_question_asked_on_screen_is_answered_logged_and_followed_up(db, monkeypatch):
    from analyst import llm

    replies = FakeModel("```sql\nSELECT channel, SUM(net_revenue) AS net_revenue FROM analytics.fct_sales GROUP BY 1\n```",
                        "```sql\n-- Understood as: <b>channel revenue in 2026</b>\nSELECT channel, SUM(net_revenue) AS net_revenue "
                        "FROM analytics.fct_sales WHERE year(order_date)=2026 GROUP BY 1\n```")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(llm.OpenAIModel, "complete", lambda self, messages: replies.complete(messages))
    monkeypatch.setattr(warehouse, "DB_PATH", db)
    screen = AppTest.from_file(APP, default_timeout=60).run()
    for question in ("Net revenue by channel", "only 2026"):
        screen.text_input(key="question").input(question)
        next(b for b in screen.button if b.label.startswith("Ask")).click()
        screen.run()
        assert not screen.exception, [e.value for e in screen.exception]
    logged = usage.events()
    assert [(e["question"], e["follow_up"]) for e in logged] == [("Net revenue by channel", 0), ("only 2026", 1)]
    assert len({e["session"] for e in logged}) == 1 and len(replies.seen[1]) == 4
    assert len(screen.session_state["thread"]) == 2
    next(b for b in screen.button if b.label == "New conversation").click().run()
    assert "thread" not in screen.session_state or screen.session_state["thread"] == []
