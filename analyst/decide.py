"""Decision engine: compares every choice against the same 2,000 possible futures and says what would change the answer.

A Decision has choices (the first is always "change nothing" and is worth 0) and uncertain inputs, each with its source.
Everything else is computed: the best choice, how sure it is, the point where the answer flips and what a test is worth.
"""
from __future__ import annotations

import json
import math
import uuid
import zlib
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Callable

import numpy as np

FUTURES = 2000
EDGE = 1.2816                      # 8 in 10 results fall between an input's low and high value
FROM_90 = EDGE / 1.6449            # turns the half-width of a 90% interval into that of an 80% one
ASSUMED = "Starting assumption: replace it with your own figure"
SCALE = {"share": 100.0}           # shares are held as 0 to 1 and shown as percentages


@dataclass(frozen=True)
class Input:
    key: str
    label: str
    low: float
    mid: float
    high: float
    kind: str                      # share, money, cents, times, count, decimal or minutes
    source: str = ASSUMED
    strength: int = 1              # 1 weak, 2 fair, 3 strong
    floor: float = 0.0
    ceiling: float = math.inf
    note: str = ""                 # "guess" or "test" once a person has changed it

    def at(self, z):
        """The value z standard deviations from the usual one; the two sides may have different widths."""
        z = np.asarray(z, dtype=float)
        width = np.where(z < 0, self.mid - self.low, self.high - self.mid)
        return np.clip(self.mid + z * width / EDGE, self.floor, self.ceiling)


@dataclass(frozen=True)
class Choice:
    key: str
    name: str
    value: Callable                # inputs -> dollars, compared with changing nothing
    cost: float = 0.0
    days: int = 0                  # days until the effect is known
    undo: str = "Nothing to undo"
    breaks: str = ""               # the rule it breaks, if any


@dataclass(frozen=True)
class Test:
    input: str
    name: str
    cost: float
    days: int


@dataclass(frozen=True)
class Decision:
    id: str
    question: str
    owner: str
    due: str
    period: str
    goal: str
    inputs: list
    choices: list
    tests: list = field(default_factory=list)
    scenarios: list = field(default_factory=list)      # (name, {input key: standard deviations from usual})
    levers: list = field(default_factory=list)
    changes: list = field(default_factory=list)
    outcome: str = "Profit"
    outside: list = field(default_factory=list)
    rules: list = field(default_factory=list)
    side_effects: list = field(default_factory=list)
    watch: list = field(default_factory=list)


def money(x: float) -> str:
    size = f"{abs(x) / 1e6:,.2f}M" if abs(x) >= 999_500 else f"{abs(x):,.0f}"
    return ("-" if x < 0 and size != "0" else "") + "$" + size


def signed(x: float) -> str:
    return ("+" if round(x) > 0 else "") + money(x)


def chance(p: float) -> str:
    """2,000 futures can never show that something is certain."""
    return "over 99%" if p > 0.99 else "under 1%" if p < 0.01 else f"{p:.0%}"


def show(x: float, kind: str) -> str:
    if kind == "share":
        return f"{100 * x:.{1 if abs(x) < 0.1 else 0}f}%"
    return {"money": money, "cents": lambda v: f"${v:,.2f}", "times": lambda v: f"{v:.2f}×", "count": lambda v: f"{v:,.0f}",
            "decimal": lambda v: f"{v:.1f}", "minutes": lambda v: f"{v:.0f} min"}[kind](x)


def share_range(hits: float, n: float) -> tuple[float, float, float]:
    """Low, usual and high for a share counted from data (80% Wilson interval, so 0 of 5 is not taken as certain)."""
    if n <= 0:
        return 0.0, 0.5, 1.0
    p, z2 = hits / n, EDGE ** 2
    centre = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = EDGE * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return min(p, max(0.0, centre - half)), p, max(p, min(1.0, centre + half))


def moved(i: Input, guess: float) -> Input:
    """A person's own value, just as uncertain as before."""
    guess = min(i.ceiling, max(i.floor, guess))
    return replace(i, mid=guess, low=max(i.floor, guess - (i.mid - i.low)), high=min(i.ceiling, guess + (i.high - i.mid)),
                   note="guess", source="Your own value")


def tested(i: Input, result: float) -> Input:
    """A measured value: a quarter of the uncertainty is left."""
    result = min(i.ceiling, max(i.floor, result))
    return replace(i, mid=result, low=max(i.floor, result - (i.mid - i.low) / 4), high=min(i.ceiling, result + (i.high - i.mid) / 4),
                   note="test", source="Your test result", strength=3)


def _normals(key: str) -> np.ndarray:
    return np.random.default_rng(zlib.crc32(key.encode())).standard_normal(FUTURES)      # the same futures on every rerun


def solve(d: Decision, safe: bool = False) -> SimpleNamespace:
    """`safe` judges choices by their bad case instead of their average."""
    z = {i.key: _normals(f"{d.id} {i.key}") for i in d.inputs}
    futures = SimpleNamespace(**{i.key: i.at(z[i.key]) for i in d.inputs})

    def point(**shifts):
        return SimpleNamespace(**{i.key: float(i.at(shifts.get(i.key, 0.0))) for i in d.inputs})

    rows = []
    for n, c in enumerate(d.choices):
        runs = np.broadcast_to(np.asarray(c.value(futures), dtype=float), (FUTURES,))
        rows.append(SimpleNamespace(choice=c, runs=runs, mean=float(runs.mean()), low=float(np.quantile(runs, 0.1)),
                                    high=float(np.quantile(runs, 0.9)), ahead=float((runs > 0).mean()) if n else None,
                                    dots=[float(q) for q in np.quantile(runs, (np.arange(20) + 0.5) / 20)]))
    allowed = [r for r in rows if not r.choice.breaks]
    score = (lambda r: r.low) if safe else (lambda r: r.mean)
    best = allowed[0]
    for r in allowed[1:]:
        if score(r) > score(best) + 1e-9:
            best = r
    blocked = max((r for r in rows if r.choice.breaks and score(r) > score(best)), key=score, default=None)
    table = np.array([r.runs for r in allowed])
    won = float((best.runs >= table.max(axis=0) - 1e-9).mean())

    def top(at):                   # the best allowed choice if the inputs were exactly this; ties go to the earlier one
        found, found_value = None, -math.inf
        for r in allowed:
            v = float(r.choice.value(at))
            if v > found_value + 1e-9:
                found, found_value = r, v
        return found, found_value

    steady = top(point())[0] is best
    ceiling = table.mean(axis=1).max()
    tests = {t.input: t for t in d.tests}
    drivers = []
    for i in d.inputs:
        ends = [float(best.choice.value(point(**{i.key: s}))) for s in (-EDGE, EDGE)]
        # what the choice would earn on average if this one input were known first
        groups = np.array_split(np.argsort(z[i.key]), 10)
        known = sum(table[:, g].mean(axis=1).max() * len(g) for g in groups) / FUTURES
        flip = None
        if steady:
            for step in np.arange(1, 21) / 10:
                for s in (-step, step):
                    other = top(point(**{i.key: s}))[0]
                    if other is not best:
                        flip = SimpleNamespace(value=float(i.at(s)), below=s < 0, other=other.choice)
                        break
                if flip:
                    break
        drivers.append(SimpleNamespace(input=i, low=min(ends), high=max(ends), swing=abs(ends[1] - ends[0]),
                                       worth=max(0.0, float(known - ceiling)), flip=flip, test=tests.get(i.key)))
    drivers.sort(key=lambda v: -v.swing)

    scenarios = []
    for name, shifts in d.scenarios:
        at = point(**shifts)
        other, other_value = top(at)
        mine = float(best.choice.value(at))
        scenarios.append(SimpleNamespace(name=name, value=mine, other=other.choice, holds=mine >= other_value - 1))

    waiting = [v for v in drivers if v.test and v.input.note != "test" and v.worth > v.test.cost]
    test = max(waiting, key=lambda v: v.worth - v.test.cost, default=None)
    if test and test.worth - test.test.cost <= 0.05 * max(abs(best.mean), 1):
        test = None                # not worth the wait
    nothing = best is rows[0]
    firm = not nothing and best.ahead >= 0.75 and 2 * sum(s.holds for s in scenarios) >= len(scenarios)
    verdict = "Test first" if test else "Hold" if nothing else "Act now" if firm else "Lean this way"
    return SimpleNamespace(decision=d, rows=rows, best=best, blocked=blocked, won=won, drivers=drivers, scenarios=scenarios,
                           test=test, nothing=nothing, verdict=verdict, against=_against(best, drivers, scenarios, nothing))


def _against(best, drivers, scenarios, nothing: bool) -> str:
    """The strongest reason not to follow the suggestion."""
    for v in drivers:
        if v.flip:
            side = "below" if v.flip.below else "above"
            return f"If “{v.input.label}” is {side} {show(v.flip.value, v.input.kind)}, “{v.flip.other.name}” is better."
    for s in scenarios:
        if not s.holds:
            return f"If this happens, “{s.other.name}” is better: {s.name[0].lower() + s.name[1:]}."
    if nothing:
        return "No single input in its likely range makes acting worthwhile."
    return f"No single input in its likely range changes the answer. The bad case is {money(best.low)}."


def memo(x) -> str:
    """The decision as a short document to send round."""
    d, b = x.decision, x.best
    lines = [f"# {d.question}", "", f"- Decides: {d.owner}", f"- By when: {d.due}", f"- Goal: {d.goal}", "",
             f"**{x.verdict}: {b.choice.name}**", ""]
    if not x.nothing:
        lines += [f"Expected {signed(b.mean)} {d.period}, likely between {money(b.low)} and {money(b.high)}. "
                  f"Ahead of changing nothing in {chance(b.ahead)} of futures tried.", ""]
    if x.test:
        lines += [f"Before you commit: {x.test.test.name} (time needed: {x.test.test.days} day{"" if x.test.test.days == 1 else "s"}, about {money(x.test.test.cost)}).", ""]
    lines += [f"Strongest reason not to: {x.against}", "", "## Choices", "", "| Choice | Expected | Bad to good case | Up-front cost |",
              "|---|---|---|---|"]
    lines += [f"| {r.choice.name}{' (not allowed: ' + r.choice.breaks + ')' if r.choice.breaks else ''} | {signed(r.mean)} | "
              f"{money(r.low)} to {money(r.high)} | {money(r.choice.cost)} |" for r in x.rows]
    lines += ["", "## Evidence", "", "| Input | Used | Likely range | Source |", "|---|---|---|---|"]
    lines += [f"| {i.label} | {show(i.mid, i.kind)} | {show(i.low, i.kind)} to {show(i.high, i.kind)} | {i.source} |" for i in d.inputs]
    lines += ["", "## Rules kept", "", *[f"- {r}" for r in d.rules], "", "## Watch afterwards", "", *[f"- {w}" for w in d.watch]]
    return "\n".join(lines) + "\n"


# ---------- decisions people made, kept with their forecast so it can be checked later ----------

def record(x, key: str, who: str, why: str) -> dict:
    row = next((r for r in x.rows if r.choice.key == key), None)
    if row is None:
        raise ValueError("Pick a choice first.")
    if row.choice.breaks:
        raise ValueError(f"That choice breaks a rule: {row.choice.breaks}.")
    if not who.strip():
        raise ValueError("Enter who is making the decision.")
    if row is not x.best and not why.strip():
        raise ValueError("This differs from the suggestion. Say why, so others can learn from it.")
    return {"id": uuid.uuid4().hex, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "question": x.decision.question,
            "choice": row.choice.name, "suggested": x.best.choice.name, "followed": row is x.best, "who": who.strip(), "why": why.strip(),
            "period": x.decision.period, "expected": row.mean, "low": row.low, "high": row.high}


def outcome(decision: dict, result: float) -> dict:
    return {"result_of": decision["id"], "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "result": float(result)}


def append(path: Path, entry: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


def read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    entries = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            entries.append(json.loads(line))
        except ValueError:
            continue               # a half-written line must not hide the rest
    return entries


def history(entries: list[dict]) -> list[dict]:
    """Decisions, newest first, each with its real result once one was entered (the latest one counts)."""
    results = {e["result_of"]: e["result"] for e in entries if "result_of" in e}
    return [{**e, "result": results.get(e["id"])} for e in reversed(entries) if "id" in e]
