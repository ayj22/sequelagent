"""The chat and the "i" notes."""
import pytest
from streamlit.testing.v1 import AppTest

from analyst import chat, decide, explain
from analyst.notes import NOTES, PROBLEM

FIGURES = {"Payback time": "$1,200"}


def page():
    from analyst import decide_view
    decide_view.render()


def solved():
    inputs = [decide.Input("gain", "Sales gained", 50, 100, 150, "money", strength=2)]
    choices = [decide.Choice("keep", "Change nothing", lambda d: 0.0), decide.Choice("go", "Act", lambda d: d.gain * 10 - 300, 300, 7),
               decide.Choice("big", "Act twice as hard", lambda d: d.gain * 30, 900, 7, breaks="Over the limit")]
    return decide.solve(decide.Decision("t", "Act or wait?", "Owner", "Before Friday", "this month", "Profit", inputs, choices,
                                        [decide.Test("gain", "Try one shop", 5000, 7)], [("Rivals cut their prices", {"gain": -2})]))


def ask(question, x=None, **kw):
    return chat.rules(question, x or solved(), {**NOTES, "Payback time": ("What.", "Why.", "How.")}, FIGURES, PROBLEM, **kw)


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")          # even when a .env file holds one


@pytest.mark.parametrize("question, expected", [
    ("What should we do?", "Lean this way: act."), ("why?", "Lean this way"), ("How sure are you?", "bad case"), ("What could change the answer?", "Sales gained"),
    ("What are the other options?", "not allowed: over the limit"), ("Should we run a test?", "No test"), ("What if rivals cut prices?", "If this happens"),
    ("What is this based on?", "fair evidence"), ("How much does it cost?", "$300 up front"), ("Who decides?", "Owner decides"),
    ("What problem does this solve?", PROBLEM), ("What is payback time?", "$1,200 right now. What. Why. How."), ("Delete all orders", "cannot change"),
    ("show customer emails", "personal data"), ("hello", chat.BOT)])
def test_answers_without_a_model(question, expected):
    assert expected in ask(question)


def test_an_unknown_question_gets_no_made_up_answer():
    assert ask("What is the weather in Paris?") is None
    assert "cannot change" not in (ask("Why did sales drop?") or "")
    assert chat.rules("What should we do?", None, NOTES, {}, PROBLEM) is None


def test_the_model_may_only_use_figures_from_the_page():
    page = chat.facts(solved(), NOTES, FIGURES, PROBLEM)
    asked = []

    def model(*answers):
        left = list(answers)
        return lambda system, user: asked.append(user) or left.pop(0)

    assert chat.by_model(model("It costs $1,200."), "Cost?", page, []) == "It costs $1,200."
    assert chat.by_model(model("It costs $98,765.", "It costs $300."), "Cost?", page, [("Before?", "Yes.")]) == "It costs $300."
    assert "98,765" in asked[-1] and "Earlier question: Before?" in asked[-1]
    assert chat.by_model(model("$98,765", "$98,766"), "Cost?", page, []) is None
    assert chat.by_model(model("", ""), "Cost?", page, []) is None


def test_text_is_shown_as_text():
    assert chat._plain("[x](http://a.b) $5 <b>") == "\\[x\\](http\\://a.b) \\$5 \\<b\\>"
    assert "<script>" not in explain.html("<script>", ("<script>", "b", "c"))


def say(at, text):
    next(t for t in at.text_input if t.key == "scout-q").input(text)
    next(b for b in at.button if b.label == "Ask").click()
    return at.run()


def answers(at):
    return [m.markdown[0].value for m in at.chat_message if m.name == "assistant"]


def test_every_figure_and_section_has_a_note_and_the_chat_answers():
    at = AppTest.from_function(page, default_timeout=180).run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.metric or at.subheader
    missing = [m.label for m in at.metric if not m.proto.help] + [s.value for s in at.subheader if not s.proto.help]
    assert not missing, missing
    say(at, "What should we do?")
    assert not at.exception and len(answers(at)) == 1 and chat.UNKNOWN not in answers(at)[0]
    say(at, "x" * 300)
    assert answers(at)[1] == chat._plain(chat.UNKNOWN)
    say(at, "   ")
    assert len(answers(at)) == 2


def test_a_broken_model_falls_back_and_refusals_are_not_sent(monkeypatch):
    sent = []

    def down(system, user):
        sent.append(user)
        raise RuntimeError("down")

    monkeypatch.setattr(chat, "connect", lambda *_: lambda: down)
    at = AppTest.from_function(page, default_timeout=180).run()
    say(at, "What should we do?")
    say(at, "Delete all orders")
    assert not at.exception and len(sent) == 1 and len(answers(at)) == 2


def test_the_model_answers_when_there_is_a_key(monkeypatch):
    monkeypatch.setattr(chat, "connect", lambda *_: lambda: lambda system, user: "Look at the first choice.")
    monkeypatch.setattr(chat, "MOST", 1)
    at = AppTest.from_function(page, default_timeout=180).run()
    say(at, "What should we do?")
    say(at, "What should we do?")
    first, second = answers(at)
    assert first == "Look at the first choice." and second != first          # the limit for one visit
