"""The Decide page: what to do about a product that comes back too often."""
import streamlit as st

from analyst import board, chat, decision, explain
from analyst.config import model_name
from analyst.llm import OpenAIModel
from analyst.notes import NOTES, PROBLEM, tip


@st.cache_data
def returned_products() -> list[dict]:
    return decision.products()


def render() -> None:
    st.html(explain.STYLE)
    st.markdown("### Decide", help=tip("Decide"))
    scout = st.container()
    st.caption("Products whose returns are furthest above usual for their category. The figures come from the same read-only data.")
    listed = [x for x in returned_products() if x["extra"] > 0][:12]
    if not listed:
        st.success("No product has more returns than usual for its category.")
        return
    names = [f"{x['name']}: {x['returned'] / x['pairs']:.0%} returned, {x['usual']:.0%} is usual" for x in listed]
    chosen = st.selectbox("Decide about", range(len(names)), format_func=names.__getitem__, key="decide-product")
    solved, item = board.board(decision.build(listed[chosen])), listed[chosen]
    figures = {"Product": item["name"], "Returned": f"{item['returned'] / item['pairs']:.0%}", "Usual for its category": f"{item['usual']:.0%}"}
    with scout:
        chat.render(solved, NOTES, figures, PROBLEM, connect=chat.connect(OpenAIModel, model_name()))
