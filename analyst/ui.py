"""Look and small building blocks shared by the app's pages."""
import html

from analyst import explain
from analyst.notes import NOTES

ACCENT = "#d93a10"


def tiles(items: list[tuple[str, str, str]]) -> str:
    """(label, value, note) tiles as HTML. Every text is escaped."""
    return '<div class="kpis">' + "".join(
        f'<div class="kpi"><div class="l">{html.escape(label)}{explain.html(label, NOTES[label])}</div><div class="n">{html.escape(value)}</div>'
        f'<div class="d">{html.escape(note)}</div></div>' for label, value, note in items) + "</div>"
