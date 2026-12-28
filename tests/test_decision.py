"""The returns decision reads the published tables and compares each product with its own category."""
from types import SimpleNamespace

import pytest

from analyst import decide, decision


def test_products_are_ranked_by_returns_above_usual(db):
    found = decision.products(db)
    assert found and [x["extra"] for x in found] == sorted((x["extra"] for x in found), reverse=True)
    assert all(0 <= x["returned"] <= x["pairs"] and 0 <= x["usual"] < 1 for x in found)


def test_a_prevented_return_saves_the_handling_and_the_margin():
    x = {"name": "A", "category": "Boots", "pairs": 1_000, "returned": 200, "margin": 40.0, "usual": 0.1, "extra": 100.0}
    choices = {c.key: c for c in decision.build(x).choices}
    at = SimpleNamespace(rate=0.2, each=10.0, words=1.0, batch=0.0)
    assert choices["words"].value(at) == pytest.approx(0.9 * 200 * 50 - decision.REWRITE)
    assert choices["stop"].value(at) == pytest.approx(200 * 10 - 800 * 40)


def test_every_listed_product_can_be_decided(db):
    for x in decision.products(db)[:12]:
        assert decide.solve(decision.build(x)).verdict
