"""The adoption page: is the analyst used, does it help, and what should be fixed next."""
import sqlite3
from datetime import datetime, timezone

import altair as alt
import pandas as pd
import streamlit as st

from analyst import explain, present, ui, usage
from analyst.notes import tip
from analyst.usage_sample import sample_events

PERIODS = {"Last 7 days": 7, "Last 30 days": 30, "Last 12 weeks": 84, "All time": None}
OUTCOMES = {"answered": "Answered", "refused": "Declined", "blocked": "Blocked", "failed": "No working query"}


def _percent(value: float | None) -> str:
    return "–" if value is None else f"{value:.0f}%"


def _bars(frame: pd.DataFrame, x: str, y: str, horizontal: bool = False) -> alt.Chart:
    tooltip = [alt.Tooltip(f"{x}:N"), alt.Tooltip(f"{y}:Q")]
    if horizontal:
        chart = alt.Chart(frame).mark_bar(color=ui.ACCENT, cornerRadiusEnd=4).encode(
            y=alt.Y(f"{x}:N", sort="-x", title=None, axis=alt.Axis(labelLimit=220)),
            x=alt.X(f"{y}:Q", title=None, axis=alt.Axis(tickMinStep=1, format="d")), tooltip=tooltip)
        return chart.properties(height=max(90, 34 * len(frame)))
    chart = alt.Chart(frame).mark_bar(color=ui.ACCENT, cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
        x=alt.X(f"{x}:N", sort=None, title=None, axis=alt.Axis(labelAngle=-40)),
        y=alt.Y(f"{y}:Q", title=y, axis=alt.Axis(tickMinStep=1, format="d", gridColor="#f0ebe8")), tooltip=tooltip)
    return chart.properties(height=260)


def render() -> None:
    st.html(explain.STYLE)
    st.markdown("### Adoption", help=tip("Adoption"))
    st.caption("Is the analyst used, does it help, and what should be fixed next.")
    try:
        real = usage.events()
    except (sqlite3.Error, OSError):
        st.error("The usage log could not be read. Move the file aside to start a new one.")
        real = []
    left, right = st.columns(2)
    source = left.radio("Data", ["Your usage", "Sample data"], index=0 if real else 1, horizontal=True, key="usage-source")
    period = right.selectbox("Period", list(PERIODS), index=2, key="usage-period")
    now = datetime.now(timezone.utc).date()
    if source == "Sample data":
        st.info("**Sample data**, generated to show this page. None of it is real usage.")
        items = sample_events(now)
    else:
        items = real
        if not usage.enabled():
            st.warning("Usage logging is turned off (SEQUELAGENT_USAGE_LOG=off).")
    items = usage.within(items, PERIODS[period], now)
    if not items:
        st.write("No questions logged in this period. Ask one on the Ask page, or look at the sample data.")
        return

    price_in, price_out = usage.prices()
    s = usage.summary(items, price_in, price_out)
    cost = "–" if s["cost"] is None else f"${s['cost']:,.2f}"
    st.html(ui.tiles([
        ("Questions", f"{s['questions']:,}", f"{s['sessions']:,} conversations"),
        ("Answer rate", _percent(s["answer_rate"]), f"{s['safely_stopped']:,} safely stopped"),
        ("Helpful rate", _percent(s["helpful_rate"]), f"from {s['rated']:,} rated"),
        ("Typical time", f"{s['median_seconds']:.1f} s", "median per question")]))
    st.html(ui.tiles([
        ("Follow-up share", _percent(s["follow_up_share"]), "of all questions"),
        ("Input tokens", f"{s['input_tokens']:,}", "sent to the model"),
        ("Output tokens", f"{s['output_tokens']:,}", "returned by the model"),
        ("Estimated cost", cost, "at your configured prices" if s["cost"] is not None else "set the two price settings")]))

    st.markdown("#### Questions per week", help=tip("Questions per week"))
    st.altair_chart(_bars(pd.DataFrame({"Week of": [f"{w:%b %-d}" for w, _ in s["by_week"]],
                                        "Questions": [n for _, n in s["by_week"]]}), "Week of", "Questions"), width="stretch")
    left, right = st.columns(2)
    with left:
        st.markdown("#### Outcomes", help=tip("Outcomes"))
        st.altair_chart(_bars(pd.DataFrame({"Outcome": [OUTCOMES.get(k, k) for k in s["by_status"]],
                                            "Questions": list(s["by_status"].values())}), "Outcome", "Questions", True), width="stretch")
    with right:
        st.markdown("#### Why answers were not helpful", help=tip("Why answers were not helpful"))
        if s["reasons"]:
            st.altair_chart(_bars(pd.DataFrame({"Reason": list(s["reasons"]), "Answers": list(s["reasons"].values())}),
                                  "Reason", "Answers", True), width="stretch")
        else:
            st.caption("No reasons recorded in this period.")

    st.markdown("#### Needs attention", help=tip("Needs attention"))
    st.caption("The newest questions that were not answered, or were rated not helpful: the backlog for new data and definitions.")
    if s["attention"]:
        st.dataframe(pd.DataFrame([{"Asked": e["asked_at"][:10], "Question": e["question"],
                                    "Outcome": OUTCOMES.get(e["status"], e["status"]), "Reason": e.get("reason") or "",
                                    "Comment": e.get("comment") or ""} for e in s["attention"]]), hide_index=True, width="stretch")
    else:
        st.caption("Nothing needs attention in this period.")
    export = pd.DataFrame(usage.export_rows(items), columns=usage.EXPORT_COLUMNS).map(present.spreadsheet_safe)
    st.download_button("Download usage CSV", export.to_csv(index=False),
                       "sample-usage.csv" if source == "Sample data" else "usage.csv", "text/csv")
