"""The Decide page draws and records a decision."""
from streamlit.testing.v1 import AppTest

from analyst import board, decide


def page():
    from analyst import board, decision
    board.board(decision.build({"name": "<b>A</b>", "category": "Boots", "pairs": 1000, "returned": 200, "margin": 40.0, "usual": 0.1, "extra": 100.0}))


def test_a_decision_is_recorded(tmp_path, monkeypatch):
    monkeypatch.setattr(board, "LOG", tmp_path / "choices.jsonl")
    at = AppTest.from_function(page, default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]
    next(t for t in at.text_input if t.label == "Your name").input("Sam")
    next(t for t in at.text_input if t.label.startswith("Why")).input("A small team this week")
    next(s for s in at.selectbox if s.label == "Your choice").select_index(1)
    next(b for b in at.button if b.label == "Record my decision").click()
    at.run()
    assert not at.exception and decide.history(decide.read(board.LOG))[0]["who"] == "Sam"
