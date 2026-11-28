"""question (and any earlier turns) -> SQL -> safety check -> run -> (repair on error) -> answer"""
from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass, field

from analyst import guardrails, present, semantic, warehouse
from analyst.config import MAX_REPAIRS

SQL_BLOCK = re.compile(r"```(?:sql)?\s*(.*?)```", re.S | re.I)
UNDERSTOOD = re.compile(r"--[ \t]*Understood as:[ \t]*([^\n]+)", re.I)
MAX_QUESTION = 500
MAX_HISTORY = 4          # earlier turns sent with a follow-up
MAX_HISTORY_SQL = 4000
FOLLOW_UP = ("(This may follow up on the questions above. If it does, keep their filters, period and measures unless this "
             "question changes them; if it is a new topic, answer it on its own. Start the SQL with one comment line: "
             "-- Understood as: <the complete question in one sentence>)")


@dataclass(frozen=True)
class Turn:
    """An earlier question and the query that answered it. Result rows are never sent back to the model."""
    question: str
    sql: str


@dataclass
class Answer:
    question: str
    status: str                      # answered | refused | blocked | failed
    message: str = ""
    sql: str = ""
    columns: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    chart: dict = field(default_factory=dict)
    attempts: int = 0
    seconds: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    follow_up: bool = False
    understood: str = ""             # for a follow-up: the full question the model says it answered

    def to_dict(self) -> dict:
        return asdict(self)


def extract_sql(text: str) -> str:
    found = SQL_BLOCK.search(text)
    return (found.group(1) if found else text).strip().rstrip(";")


def conversation(history, question: str) -> list[dict]:
    """The messages for the model: the instructions, up to MAX_HISTORY earlier turns, then the new question."""
    messages = [{"role": "system", "content": semantic.system_prompt()}]
    for turn in history:
        messages += [{"role": "user", "content": turn.question[:MAX_QUESTION]},
                     {"role": "assistant", "content": f"```sql\n{turn.sql[:MAX_HISTORY_SQL]}\n```"}]
    messages.append({"role": "user", "content": f"{question}\n\n{FOLLOW_UP}" if history else question})
    return messages


def ask(question: str, model, db_path=None, max_repairs: int = MAX_REPAIRS, on_step=lambda step: None,
        history: list[Turn] | tuple = ()) -> Answer:
    """`on_step` is told what is happening ("writing", "checking", "running", "repairing") so a screen can show progress.
    `history` holds earlier answered turns, oldest first; with it, the question is treated as a possible follow-up."""
    question = " ".join((question or "").split())
    history = list(history)[-MAX_HISTORY:]
    answer = Answer(question=question, status="failed", follow_up=bool(history))
    if not question or len(question) > MAX_QUESTION:
        answer.message = f"Ask a question of 1 to {MAX_QUESTION} characters."
        return answer
    started = time.monotonic()
    messages = conversation(history, question)
    for attempt in range(1, max_repairs + 2):
        on_step("writing" if attempt == 1 else "repairing")
        reply = model.complete(messages)
        answer.attempts = attempt
        answer.input_tokens += reply.input_tokens
        answer.output_tokens += reply.output_tokens
        if reply.text.strip().upper().startswith("CANNOT_ANSWER"):
            answer.status = "refused"
            answer.message = reply.text.split(":", 1)[-1].strip() or "The data cannot answer this."
            break
        answer.sql = extract_sql(reply.text)
        if history:
            found = UNDERSTOOD.search(answer.sql)
            answer.understood = found.group(1).strip()[:300] if found else ""
        try:
            on_step("checking")
            safe_sql = guardrails.check(answer.sql)
            on_step("running")
            columns, rows = warehouse.run(safe_sql, db_path)
        except guardrails.Blocked as exc:           # unsafe: refuse, do not coach the model around the rule
            answer.status, answer.message = "blocked", str(exc)
            break
        except (guardrails.Invalid, warehouse.QueryError) as exc:
            answer.message = str(exc)
            messages += [{"role": "assistant", "content": reply.text},
                         {"role": "user", "content": f"That query failed: {exc}\nReply with a corrected query in a ```sql block."}]
            continue
        rows = present.in_size_order(columns, rows, answer.sql)
        answer.status, answer.columns, answer.rows = "answered", columns, [list(r) for r in rows]
        answer.chart = present.chart_for(columns, rows)
        answer.message = present.summarize(columns, rows)
        break
    answer.seconds = round(time.monotonic() - started, 2)
    return answer
