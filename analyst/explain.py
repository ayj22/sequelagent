"""The "i" notes: what a figure or section is, why it matters and how it helps. Each note is a (what, why, how) tuple."""
from __future__ import annotations

from html import escape

PARTS = ("What it is", "Why it matters", "How it helps")
STYLE = """<style>
[data-testid="stTooltipIcon"] svg {display: none;}
[data-testid="stTooltipIcon"] button::before, [data-testid="stTooltipIcon"]:not(:has(button))::before {content: "i";}
[data-testid="stTooltipIcon"] button::before, [data-testid="stTooltipIcon"]:not(:has(button))::before, .note summary {display: inline-grid;
  place-items: center; width: 18px; height: 18px; border: 1.5px solid #c93308; border-radius: 50%; background: #fff; color: #c93308;
  font: italic 700 12px/1 Georgia, "Times New Roman", serif; cursor: pointer;}
.note {display: inline-block; vertical-align: middle; margin-left: 6px;} .note summary {list-style: none;} .note summary::-webkit-details-marker {display: none;}
.note[open] {display: block; margin: 6px 0;} .note[open] summary {background: #c93308; color: #fff;}
.note p {margin: 6px 0 0; font-size: .84rem; line-height: 1.4; color: #140e0c; font-weight: 400;}
</style>"""

BOARD = {
    "The suggestion": ("The choice expected to do best, with its likely range and the strongest argument against it.",
                       "A recommendation without its doubt is easy to over-trust.",
                       "You can see in a few seconds what to do, how sure it is, and whether to test first."),
    "What are the choices?": ("Every option side by side, including changing nothing. The bar runs from a bad case to a good case, and the mark is the average.",
                              "Comparing with changing nothing shows whether acting is worth it at all.",
                              "You can trade off gain, risk, cost and how easily each choice can be undone."),
    "How sure are we?": ("Twenty equally likely results for the suggested choice. Orange dots come out ahead.",
                         "An average can hide a real chance of losing money.", "Count the grey dots to see how often it would go wrong."),
    "What is this based on?": ("Each number behind the result, with where it came from and how strong that evidence is.",
                               "A result is only as good as its weakest input.", "Move a slider if you know better, and the whole page recalculates."),
    "How does it work?": ("The path from what you control, to what it changes, to the result.",
                          "It shows the logic, so people can disagree with a step and not only with the answer.",
                          "Use it to explain the decision and to spot what is outside your control."),
    "What could change the answer?": ("How far the result moves when one input goes from low to high. The longest bar matters most.",
                                      "Most inputs hardly matter, while one or two decide the result.",
                                      "It tells you which number to check first, and at what point another choice becomes better."),
    "Is it worth finding out more?": ("What a small test would cost, against the most its answer could be worth.",
                                      "Testing everything is slow, and testing nothing is a gamble.", "Run a test only when it is worth more than it costs."),
    "What if things go differently?": ("The suggestion tried against specific events.", "A plan that works only when all goes well is fragile.",
                                       "You see in advance which event would make another choice better."),
    "Make the decision": ("The place where a named person picks a choice and gives a reason.", "The tool advises and a person stays responsible.",
                          "The reason and the forecast are kept, so the decision can be reviewed fairly later."),
    "After you decide": ("What to watch, the rules the suggestion keeps to, and its side effects.", "A good decision can turn bad when conditions change.",
                         "It names the point at which to think again."),
    "Did past decisions work?": ("Each past decision with its forecast and what really happened.",
                                 "Without this check, nobody learns whether the forecasts can be trusted.",
                                 "About 8 in 10 results should fall in the likely range. Fewer means the tool is too confident."),
}


def md(note: tuple[str, str, str]) -> str:
    """For the `help` of any Streamlit element."""
    return "\n\n".join(f"**{part}:** {text}" for part, text in zip(PARTS, note)).replace("$", "\\$")


def html(name: str, note: tuple[str, str, str]) -> str:
    """For figures drawn as HTML: opens on a click, a tap or the Enter key."""
    return (f'<details class="note"><summary title="About: {escape(name)}">i</summary>'
            + "".join(f"<p><b>{part}:</b> {escape(text)}</p>" for part, text in zip(PARTS, note)) + "</details>")
