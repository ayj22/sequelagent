"""Draws a Decision on one page: the suggestion, the choices, the evidence, what could change it, and what people decided."""
from __future__ import annotations

from html import escape as e
from pathlib import Path

import streamlit as st

from . import decide, explain
from .decide import SCALE, Decision, money, show, signed

LOG = Path(__file__).resolve().parent.parent / "data" / "choices.jsonl"
GRADES = {1: ("Weak", "bad"), 2: ("Fair", "mid"), 3: ("Strong", "ok")}
TONES = {"Act now": "ok", "Test first": "mid", "Lean this way": "mid", "Hold": ""}
FORMATS = {"share": "%.1f%%", "money": "$%.0f", "cents": "$%.2f", "times": "%.2f×", "count": "%.0f", "decimal": "%.1f", "minutes": "%.0f min"}
STYLE = """<style>
.dv {color: #140e0c; font-size: .95rem; line-height: 1.45;} .dv p {margin: 0 0 8px;} .dv small, .dv .muted {color: #5b5552; font-size: .84rem;}
.dv h2 {font-family: "Sofia Sans Condensed", sans-serif; font-weight: 800; font-size: 1.9rem; line-height: 1.08; margin: 4px 0 10px; padding: 0;}
.dv.verdict {display: grid; grid-template-columns: 1fr 1.25fr; border: 2px solid #140e0c; border-radius: 16px; overflow: hidden;}
.dv.verdict > div {padding: 20px 24px;} .dv .ask {background: #140e0c; color: #fff;} .dv .ask dt {color: #c9bfba; font-size: .8rem;}
.dv .ask dd {margin: 0 0 10px; padding: 0;} .dv .ask dl {margin: 0; padding: 0;} .dv .num {font-family: "Sofia Sans Condensed", sans-serif; font-size: 2.1rem; color: #c93308;}
.dv .con {border-left: 5px solid #d93a10; padding: 2px 0 2px 12px; margin-top: 12px;}
.dv .tag {display: inline-block; border: 0; margin: 0; border-radius: 999px; padding: 2px 10px; font-size: .78rem; font-weight: 700; background: #ece7e4; color: #140e0c; white-space: nowrap;}
.dv .tag.ok {background: #d8f0e6; color: #0b5a3f;} .dv .tag.mid {background: #fdeae4; color: #a82c08;} .dv .tag.bad {background: #140e0c; color: #fff;}
.dv .scroll {overflow-x: auto;} .dv table {border-collapse: collapse; width: 100%; min-width: 300px;} .dv.wide table {min-width: 860px;}
.dv th {text-align: left; font-size: .8rem; color: #5b5552; font-weight: 600; border-bottom: 2px solid #140e0c; padding: 6px 12px 6px 0; vertical-align: bottom;}
.dv td {border-bottom: 1px solid #e4dfdc; padding: 9px 12px 9px 0; vertical-align: top;}
.dv .range {position: relative; height: 12px; background: #f1edea; border-radius: 6px; min-width: 150px; margin: 5px 0;}
.dv .range i {position: absolute; top: 0; bottom: 0; background: #b9afaa; border-radius: 6px;} .dv .range i.on {background: #ff7a4d;}
.dv .range b {position: absolute; top: -3px; width: 3px; height: 18px; background: #140e0c;} .dv .range u {position: absolute; top: -4px; height: 20px; border-left: 1px dashed #5b5552;}
.dv .flow {display: flex; gap: 10px; align-items: stretch; flex-wrap: wrap;} .dv .flow > div {flex: 1 1 130px; background: #f6f3f1; border-radius: 12px; padding: 10px 12px;}
.dv .flow small, .dv .flow span {display: block;} .dv .flow span {font-weight: 600; margin-top: 4px;} .dv .flow .out {background: #ff4a1c;} .dv .flow .out small {color: #160a06;}
.dv ul {margin: 0 0 8px; padding-left: 20px;} .dv .dots {position: relative; display: grid; grid-template-columns: repeat(14, 1fr); align-items: end; border-bottom: 2px solid #140e0c; padding-top: 12px;}
.dv .dots div {display: flex; flex-direction: column; align-items: center; gap: 2px; padding-bottom: 2px;} .dv .dots i {width: 15px; height: 15px; border-radius: 50%; background: #8b807b;}
.dv .dots i.on {background: #ff4a1c;} .dv .dots u {position: absolute; top: 0; bottom: 0; border-left: 1px dashed #140e0c;} .dv .ends {display: flex; justify-content: space-between; margin: 4px 0 8px;}
@media (max-width: 760px) {.dv.verdict {grid-template-columns: 1fr;} .dv h2 {font-size: 1.6rem;}}
</style>"""


def _html(body: str, extra: str = "") -> None:
    st.html(f'<div class="dv {extra}">{body}</div>')


def _days(n: int) -> str:
    return f"{n} day" + ("" if n == 1 else "s")


def _tag(text: str, tone: str = "") -> str:
    return f'<span class="tag {tone}">{e(text)}</span>'


def _table(head: list[str], rows: list[list[str]]) -> str:
    """Cells are ready-made HTML: every caller escapes its own text."""
    cells = lambda tag, row: "".join(f"<{tag}>{c}</{tag}>" for c in row)
    return f'<div class="scroll"><table><tr>{cells("th", head)}</tr>{"".join(f"<tr>{cells("td", r)}</tr>" for r in rows)}</table></div>'


def _scale(values: list[float]):
    low, high = min(values), max(values)
    width = (high - low) or 1.0
    return lambda v: 100 * (v - low) / width


def _verdict(x) -> None:
    d, b = x.decision, x.best
    facts = "".join(f"<dt>{k}</dt><dd>{e(v)}</dd>" for k, v in (("Decides", d.owner), ("By when", d.due), ("Goal", d.goal)))
    if x.nothing:
        result = f"<p>No allowed choice is expected to do better {e(d.period)}.</p>"
    else:
        result = (f'<p><b class="num">{signed(b.mean)}</b> expected {e(d.period)}, against “{e(d.choices[0].name)}”.</p>'
                  f"<p>Likely between <b>{money(b.low)}</b> and <b>{money(b.high)}</b>. It comes out ahead in <b>{decide.chance(b.ahead)}</b> of futures tried.</p>")
    test = ""
    if x.test:
        t = x.test.test
        test = (f"<p><b>Before you commit:</b> {e(t.name)}. It costs about {money(t.cost)}, takes {_days(t.days)}, and is worth up to "
                f"{money(x.test.worth)}.</p>")
    _html(f'<div class="ask"><h2>{e(d.question)}</h2><dl>{facts}</dl></div><div>{_tag(x.verdict, TONES[x.verdict])}{explain.html('The suggestion', explain.BOARD['The suggestion'])}'
          f'<h2>{e(b.choice.name)}</h2>{result}{test}<p class="con"><b>Strongest reason not to:</b> {e(x.against)}</p></div>', "verdict")


def _choices(x) -> None:
    at = _scale([0, *(r.low for r in x.rows), *(r.high for r in x.rows), *(r.mean for r in x.rows)])
    rows = []
    for n, r in enumerate(x.rows):
        c, best = r.choice, r is x.best
        name = f"<b>{e(c.name)}</b> {_tag('Suggested', 'ok')}" if best else e(c.name)
        name += f" {_tag(c.breaks, 'bad')}" if c.breaks else ""
        bar = (f'<div class="range"><u style="left:{at(0):.1f}%"></u><i class="{"on" if best else ""}" style="left:{at(r.low):.1f}%;'
               f'width:{max(0.5, at(r.high) - at(r.low)):.1f}%"></i><b style="left:{at(r.mean):.1f}%"></b></div>'
               f"<small>{money(r.low)} to {money(r.high)}</small>")
        rows.append([name, f"<b>{signed(r.mean)}</b>", bar if n else "–", decide.chance(r.ahead) if n else "–", money(c.cost), str(c.days or "–"), e(c.undo)])
    _html(_table(["Choice", "Expected", "Bad to good case", "Ahead of changing nothing", "Up-front cost", "Days to know", "Can it be undone?"], rows)
          + f'<p class="muted">Every choice is tried against the same {decide.FUTURES:,} possible futures. The suggested one is the best of all in '
          f"{decide.chance(x.won)} of them.</p>", "wide")
    if x.blocked:
        _html(f'<p class="con"><b>What a rule costs:</b> “{e(x.blocked.choice.name)}” would do {money(x.blocked.mean - x.best.mean)} better on average, '
              f"but it is not allowed: {e(x.blocked.choice.breaks)}. Check that the rule is still worth it.</p>")


def _dots(x) -> None:
    if x.nothing:
        _html('<p class="muted">The suggestion is to change nothing, so there is no result to forecast.</p>')
        return
    dots = x.best.dots             # drawn with plain blocks: Streamlit removes SVG from HTML
    low, high = min(0, dots[0]), max(1, dots[-1])
    piles: list[list[float]] = [[] for _ in range(14)]
    for v in dots:
        piles[min(13, int(14 * (v - low) / (high - low)))].append(v)
    columns = "".join("<div>" + "".join(f'<i class="{"on" if v > 0 else ""}" title="{money(v)}"></i>' for v in pile) + "</div>" for pile in piles)
    zero = 100 * (0 - low) / (high - low)
    _html(f'<div class="dots" role="img" aria-label="Twenty equally likely results from {money(dots[0])} to {money(dots[-1])}">{columns}'
          f'<u style="left:{zero:.1f}%"></u></div><div class="ends"><small>{money(low)}</small><small>{money(high)}</small></div>'
          f'<p class="muted">20 equally likely results for the suggested choice. {sum(v > 0 for v in dots)} of 20 come out ahead (orange). '
          "The dashed line is changing nothing.</p>")


def _swings(x) -> None:
    moving = [v for v in x.drivers if v.swing > 1]
    if not moving:
        _html('<p class="muted">Nothing moves the result: the suggestion is to change nothing.</p>')
        return
    at = _scale([v for m in moving for v in (m.low, m.high)])
    rows = []
    for v in moving:
        note = f"<small>{money(v.low)} to {money(v.high)}</small>"
        if v.flip:
            note += f"<br><small><b>Changes the answer</b> {'below' if v.flip.below else 'above'} {show(v.flip.value, v.input.kind)}</small>"
        rows.append([e(v.input.label), f'<div class="range"><i class="on" style="left:{at(v.low):.1f}%;width:{max(0.5, at(v.high) - at(v.low)):.1f}%"></i></div>{note}'])
    _html(_table(["Input", "Result across its likely range"], rows))


def _slider_key(d: Decision, i) -> str:
    # new evidence makes a new slider, so an old guess is never kept against it
    return f"guess|{d.id}|{i.key}|{i.low:.5g}|{i.mid:.5g}|{i.high:.5g}"


def _bounds(i) -> tuple[float, float]:
    reach = 0.5 * (i.high - i.low)
    low, high = max(i.floor, i.low - reach), min(i.ceiling, i.high + reach)
    return (low, high) if high > low else (low, low + 1)


def _changed(d: Decision) -> list:
    """The inputs with this visitor's slider positions and test results applied."""
    out = []
    for i in d.inputs:
        key, scale = _slider_key(d, i), SCALE.get(i.kind, 1.0)
        low, high = _bounds(i)
        value, result = st.session_state.get(key), st.session_state.get("test|" + key)
        if result is not None:
            i = decide.tested(i, result)
        elif value is not None and abs(value / scale - i.mid) > (high - low) / 150:
            i = decide.moved(i, value / scale)
        out.append(i)
    return out


def _evidence(d: Decision, now: list) -> None:
    for i, used in zip(d.inputs, now):
        scale, (low, high) = SCALE.get(i.kind, 1.0), _bounds(i)
        grade, tone = GRADES[used.strength]
        st.slider(i.label, low * scale, high * scale, i.mid * scale, step=(high - low) * scale / 100, format=FORMATS[i.kind],
                  key=_slider_key(d, i), disabled=used.note == "test")
        _html(f"<small>{e(used.source)}. Likely {show(used.low, i.kind)} to {show(used.high, i.kind)}.</small> {_tag(grade, tone)}")
    if any(i.note for i in now):
        def clear():
            for i in d.inputs:
                st.session_state.pop(_slider_key(d, i), None)
                st.session_state.pop("test|" + _slider_key(d, i), None)
        st.button("Go back to the evidence", on_click=clear, key="clear-guesses")


def _tests(x, original: dict) -> None:
    listed = sorted((v for v in x.drivers if v.test), key=lambda v: -v.worth)
    _html(_table(["Unknown", "Test", "Cost", "Worth up to"], [
        [e(v.input.label), f"{e(v.test.name)} <small>({_days(v.test.days)})</small>", money(v.test.cost),
         _tag("Done", "ok") if v.input.note == "test" else f"<b>{money(v.worth)}</b>" if v.worth > v.test.cost else money(v.worth)] for v in listed])
        + '<p class="muted">A test is worth running only if the answer could change the decision by more than it costs.</p>')
    waiting = {v.input.label: original[v.input.key] for v in listed if v.input.note != "test"}
    if not waiting:
        return
    with st.expander("Enter a test result"):
        i = waiting[st.selectbox("What did you test?", list(waiting), key="test-pick")]
        scale, key = SCALE.get(i.kind, 1.0), _slider_key(x.decision, i)
        top = None if i.ceiling == float("inf") else i.ceiling * scale
        value = st.number_input("What did you find?" + (" (%)" if i.kind == "share" else ""), i.floor * scale, top, i.mid * scale, key="found|" + key)

        def use():
            st.session_state["test|" + key] = value / scale
        st.button("Use this result", on_click=use, key="use-test")


def _scenarios(x) -> None:
    _html(_table(["If this happens", "The suggestion gives", "Still the best?"], [
        [e(s.name), signed(s.value), _tag("Yes", "ok") if s.holds else f"{_tag('No', 'bad')} {e(s.other.name)}"] for s in x.scenarios]))


def _works(d: Decision) -> None:
    column = lambda title, items, tone="": f'<div class="{tone}"><small>{title}</small>{"".join(f"<span>{e(i)}</span>" for i in items)}</div>'
    _html(f'<div class="flow">{column("You choose", d.levers)}{column("Which changes", d.changes)}{column("Which gives", [d.outcome], "out")}</div>'
          f'<p class="muted" style="margin-top:10px"><b>Outside your control:</b> {e(", ".join(d.outside))}.</p>')


def _bullets(items: list[str]) -> str:
    return "<ul>" + "".join(f"<li>{e(i)}</li>" for i in items) + "</ul>"


def _shared_copy() -> bool:
    """On Streamlit's public hosting everyone shares one disk, so visitors' decisions stay in their own session."""
    return LOG.is_relative_to("/mount/src")


def _entries() -> list[dict]:
    return st.session_state.setdefault("decisions", []) if _shared_copy() else decide.read(LOG)


def _save(entry: dict) -> None:
    if _shared_copy():
        _entries().append(entry)
    else:
        decide.append(LOG, entry)


def _decide(x) -> None:
    d = x.decision
    turn = st.session_state.setdefault("decision-turn", 0)          # a new number empties the form after a decision is saved
    keys = {r.choice.name + (" (breaks a rule)" if r.choice.breaks else ""): r.choice.key for r in x.rows}
    with st.form(f"decide-{d.id}-{turn}"):
        pick = st.selectbox("Your choice", list(keys), index=None, placeholder="Choose one")
        who = st.text_input("Your name", max_chars=80)
        why = st.text_input("Why (needed if you go against the suggestion)", max_chars=300)
        sent = st.form_submit_button("Record my decision", type="primary")
    if sent:
        try:
            _save(decide.record(x, keys.get(pick), who, why))
        except ValueError as exc:
            st.error(str(exc))
        else:
            st.session_state["decision-turn"] = turn + 1
            st.session_state["decision-saved"] = True
            st.rerun()
    if st.session_state.pop("decision-saved", False):
        st.success("Decision recorded with its forecast. Nothing is sent to any other system.")
    st.download_button("Download this page as a memo", decide.memo(x), "decision-memo.md", "text/markdown")


def _after(x) -> None:
    flip = next((v for v in x.drivers if v.flip), None)
    again = (f"Think again if “{flip.input.label}” is {'below' if flip.flip.below else 'above'} {show(flip.flip.value, flip.input.kind)}" if flip
             else f"Think again if the result falls below {money(x.best.low)}")
    _html(f"<p><b>Watch</b></p>{_bullets([*x.decision.watch, again])}<p><b>Rules it keeps to</b></p>{_bullets(x.decision.rules)}"
          f"<p><b>Side effects to plan for</b></p>{_bullets(x.decision.side_effects)}")


def _track() -> None:
    past = decide.history(_entries())
    if not past:
        _html('<p class="muted">Each decision is kept with its forecast. Come back and enter what really happened to see how good the forecasts are.</p>')
        return
    inside = lambda p: p["low"] - 1 <= p["result"] <= p["high"] + 1
    _html(_table(["Decision", "By", "Expected", "Real result", "In the likely range?"], [
        [f"{e(p['choice'])}{'' if p['followed'] else ' ' + _tag('Against the suggestion', 'mid')}<br><small>{e(p['question'])}</small>", e(p["who"]),
         f"{signed(p['expected'])}<br><small>{money(p['low'])} to {money(p['high'])}</small>",
         "Waiting" if p["result"] is None else f"<b>{signed(p['result'])}</b>",
         "–" if p["result"] is None else _tag("Yes", "ok") if inside(p) else _tag("No", "bad")] for p in past[:12]]))
    done = [p for p in past if p["result"] is not None]
    if done:
        _html(f"<p>{sum(map(inside, done))} of {len(done)} results fell in the likely range. About 8 in 10 should. Expected "
              f"{signed(sum(p['expected'] for p in done))}, got <b>{signed(sum(p['result'] for p in done))}</b>.</p>")
    waiting = {p["id"]: p for p in past if p["result"] is None}
    if waiting:
        with st.expander("Enter a real result"):
            chosen = st.selectbox("Decision", list(waiting), format_func=lambda k: f"{waiting[k]['choice']} ({waiting[k]['at'][:10]})", key="result-pick")
            value = st.number_input("What it really earned or saved ($)", value=0.0, step=100.0, key=f"result-{chosen}")
            if st.button("Save the result", key="save-result"):
                _save(decide.outcome(waiting[chosen], value))
                st.rerun()


def _card(title: str):
    box = st.container(border=True)
    box.subheader(title, help=explain.md(explain.BOARD[title]))
    return box


def board(d: Decision):
    """The whole decision on one page. Returns the solved decision, so the chat can answer from it."""
    st.html(STYLE + explain.STYLE)
    original = {i.key: i for i in d.inputs}
    now = _changed(d)
    current = decide.replace(d, inputs=now)
    top = st.empty()
    with _card("What are the choices?"):
        goal = st.radio("Judge by", ["The best average", "The best bad case"], horizontal=True, key="judge-by")
        x = decide.solve(current, safe=goal == "The best bad case")
        _choices(x)
    with top.container():
        _verdict(x)
    left, right = st.columns(2)
    with left:
        with _card("How sure are we?"):
            _dots(x)
        with _card("What is this based on?"):
            st.caption("Move a slider if you know better. The whole page recalculates.")
            _evidence(d, now)
        with _card("How does it work?"):
            _works(d)
    with right:
        with _card("What could change the answer?"):
            _swings(x)
        with _card("Is it worth finding out more?"):
            _tests(x, original)
        with _card("What if things go differently?"):
            _scenarios(x)
    left, right = st.columns(2)
    with left, _card("Make the decision"):
        _decide(x)
    with right, _card("After you decide"):
        _after(x)
    with _card("Did past decisions work?"):
        _track()
    return x
