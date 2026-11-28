"""What people asked and how it went: a local SQLite log, written without email addresses, card, phone or long numbers.

The log is for the product owner. A failure to write it is reported in the server log and never stops an answer."""
from __future__ import annotations

import logging
import os
import re
import sqlite3
import statistics
import uuid
from collections import Counter
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from analyst.config import ROOT

log = logging.getLogger(__name__)

AGENT = "SequelAgent"
REASONS = ["Wrong numbers", "Misunderstood the question", "Missing data", "Hard to read", "Too slow", "Other"]
MAX_COMMENT = 300
# the columns of the CSV export, in order; other tools may rely on them
EXPORT_COLUMNS = ["agent", "event_id", "asked_at", "session", "source", "question", "status", "follow_up", "seconds",
                  "input_tokens", "output_tokens", "model", "helpful", "reason"]
SCHEMA = """CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY, asked_at TEXT NOT NULL, session TEXT NOT NULL, source TEXT NOT NULL, question TEXT NOT NULL,
    status TEXT NOT NULL, follow_up INTEGER NOT NULL, attempts INTEGER NOT NULL, seconds REAL NOT NULL,
    input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL, model TEXT NOT NULL, sql TEXT NOT NULL,
    helpful INTEGER, reason TEXT, comment TEXT)"""
PRIVATE = [
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
    (re.compile(r"(?<!\d)\d{4}([ -]?)\d{4}\1\d{4}\1\d{1,7}(?!\d)"), "[number]"),             # card numbers
    (re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)"), "[number]"),                             # national id numbers
    (re.compile(r"(?<!\d)(?:\+?1[ .-]?)?(?:\(\d{3}\)|\d{3})[ .-]?\d{3}[ .-]?\d{4}(?!\d)"), "[number]"),   # phone numbers
    (re.compile(r"\d{7,}"), "[number]"),
]


def redact(text: str) -> str:
    """Remove the personal details that have a recognisable shape. Names cannot be recognised this way."""
    for pattern, replacement in PRIVATE:
        text = pattern.sub(replacement, text)
    return text


def path() -> Path:
    return Path(os.environ.get("SEQUELAGENT_USAGE_DB") or ROOT / "data" / "usage.db")


def enabled() -> bool:
    return os.environ.get("SEQUELAGENT_USAGE_LOG", "on").strip().lower() != "off"


def _connect() -> sqlite3.Connection:
    file = path()
    file.parent.mkdir(parents=True, exist_ok=True)
    new = not file.exists()
    con = sqlite3.connect(file, timeout=5)
    con.row_factory = sqlite3.Row
    if new:
        os.chmod(file, 0o600)                       # questions are readable by their owner only
    con.execute(SCHEMA)
    return con


def record(answer, session: str, source: str, model: str, now: datetime | None = None) -> str | None:
    """Log one answered, refused, blocked or failed question. Returns its id, or None when nothing was written."""
    if not enabled() or not answer.attempts:        # a question that never reached the model is not usage
        return None
    event_id = uuid.uuid4().hex
    row = (event_id, (now or datetime.now(timezone.utc)).isoformat(timespec="seconds"), session[:64], source,
           redact(answer.question), answer.status, int(answer.follow_up), answer.attempts, answer.seconds,
           answer.input_tokens, answer.output_tokens, model, redact(answer.sql))
    try:
        with closing(_connect()) as con, con:
            con.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,NULL,NULL,NULL)", row)
    except (sqlite3.Error, OSError) as exc:
        log.warning("the usage log could not be written: %s", type(exc).__name__)
        return None
    return event_id


def rate(event_id: str, helpful: bool, reason: str | None = None, comment: str = "") -> bool:
    """Save feedback on a logged question, replacing earlier feedback. False when the question is unknown or not saved."""
    if reason is not None and reason not in REASONS:
        raise ValueError("unknown reason")
    if helpful:
        reason, comment = None, ""
    try:
        with closing(_connect()) as con, con:
            done = con.execute("UPDATE events SET helpful = ?, reason = ?, comment = ? WHERE event_id = ?",
                               (int(helpful), reason, redact(comment.strip())[:MAX_COMMENT], event_id))
            return done.rowcount == 1
    except (sqlite3.Error, OSError) as exc:
        log.warning("feedback could not be written: %s", type(exc).__name__)
        return False


def events() -> list[dict]:
    """Every logged question, oldest first."""
    if not path().exists():
        return []
    with closing(_connect()) as con:
        return [dict(r) for r in con.execute("SELECT * FROM events ORDER BY asked_at, rowid")]


def export_rows(items: list[dict]) -> list[dict]:
    return [{column: AGENT if column == "agent" else e.get(column) for column in EXPORT_COLUMNS} for e in items]


def prices() -> tuple[float | None, float | None]:
    """US dollars per million input and output tokens, from the settings. None when not set or not a sensible number."""
    found = []
    for name in ("SEQUELAGENT_PRICE_IN", "SEQUELAGENT_PRICE_OUT"):
        try:
            value = float(os.environ.get(name, ""))
        except ValueError:
            value = None
        found.append(value if value is not None and 0 <= value < float("inf") else None)
    return found[0], found[1]


def within(items: list[dict], days: int | None, today: date) -> list[dict]:
    """The questions of the last `days` days, counting today; all of them when days is None."""
    if days is None:
        return items
    first = (today - timedelta(days=days - 1)).isoformat()
    return [e for e in items if e["asked_at"][:10] >= first]


def summary(items: list[dict], price_in: float | None = None, price_out: float | None = None) -> dict:
    """The adoption measures defined in docs/SPEC.md. Rates are percentages, and None when there is nothing to divide by."""
    def share(part: int, whole: int) -> float | None:
        return 100 * part / whole if whole else None

    n = len(items)
    rated = [e for e in items if e.get("helpful") is not None]
    tokens_in, tokens_out = sum(e["input_tokens"] for e in items), sum(e["output_tokens"] for e in items)
    weeks: Counter = Counter()
    for e in items:
        day = date.fromisoformat(e["asked_at"][:10])
        weeks[day - timedelta(days=day.weekday())] += 1
    attention = [e for e in reversed(items) if e["status"] != "answered" or e.get("helpful") == 0]
    return {
        "questions": n,
        "answer_rate": share(sum(e["status"] == "answered" for e in items), n),
        "safely_stopped": sum(e["status"] in ("refused", "blocked") for e in items),
        "follow_up_share": share(sum(bool(e["follow_up"]) for e in items), n),
        "sessions": len({e["session"] for e in items}),
        "rated": len(rated),
        "helpful_rate": share(sum(e["helpful"] == 1 for e in rated), len(rated)),
        "median_seconds": statistics.median(e["seconds"] for e in items) if items else None,
        "input_tokens": tokens_in,
        "output_tokens": tokens_out,
        "cost": None if price_in is None or price_out is None else (tokens_in * price_in + tokens_out * price_out) / 1e6,
        "by_week": sorted(weeks.items()),
        "by_status": Counter(e["status"] for e in items),
        "reasons": Counter(e["reason"] for e in rated if e["helpful"] == 0 and e.get("reason")),
        "attention": attention[:25],
    }
