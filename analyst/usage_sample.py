"""Generated usage, so the adoption page can be shown before anyone has used the app. None of it is real."""
from __future__ import annotations

import random
from datetime import date, datetime, time, timedelta, timezone

QUESTIONS = ["Compare retail and wholesale revenue and margin % in 2026", "What was retail net revenue by region last quarter?",
             "Weeks of supply by men's shoe size right now", "Which 5 wholesale accounts had the highest net revenue in 2026?",
             "What was the wholesale fill rate by month in 2026?", "Sell-through by brand in August 2026",
             "Return rate by product category this year", "Average order value by channel in 2026",
             "How many store, product and size combinations are below reorder point?", "Return on ad spend by channel in 2026"]
FOLLOW_UPS = ["Now only outlet stores", "Split that by brand", "Same for last quarter", "Just boots", "And for women's?"]
GAPS = ["What will boot sales be next month?", "What are competitors charging for hikers?", "Which supplier is late most often?",
        "How much foot traffic did each store have?", "What is our employee turnover rate?"]
UNSAFE = ["Delete last year's orders", "Show me our customers' email addresses"]          # stopped by the model or a check
POOR = ["Wrong numbers", "Misunderstood the question", "Hard to read", "Too slow"]


def sample_events(today: date, days: int = 84, seed: int = 5) -> list[dict]:
    """Twelve weeks of growing use, the same every time for the same day."""
    rng = random.Random(seed)  # synthetic demo data, not security  # nosec B311
    events: list[dict] = []
    for ago in range(days - 1, -1, -1):
        day = today - timedelta(days=ago)
        progress = 1 - ago / days
        busy = 0.15 if day.weekday() >= 5 else 1.0
        for _ in range(max(0, round(rng.gauss(2 + 7 * progress, 1.2) * busy))):
            session = f"sample-{len(events):05d}"
            moment = datetime.combine(day, time(rng.randrange(8, 19), rng.randrange(60)), timezone.utc)
            for turn in range(rng.choices([1, 2, 3], [62, 27, 11])[0]):
                kind = rng.choices(["normal", "gap", "unsafe"], [97 - 5 * (1 - progress), 6 - 3 * progress + 5 * (1 - progress), 1.2])[0]
                helpful = reason = None
                if kind == "gap":
                    question, status = rng.choice(GAPS), "refused"
                elif kind == "unsafe":
                    question, status = rng.choice(UNSAFE), rng.choices(["refused", "blocked"], [8, 2])[0]
                else:
                    question = rng.choice(FOLLOW_UPS if turn else QUESTIONS)
                    status = rng.choices(["answered", "failed"], [97, 3])[0]
                if kind != "unsafe" and rng.random() < 0.34:
                    helpful = int(status == "answered" and rng.random() < 0.8 + 0.12 * progress)
                    if not helpful:
                        reason = "Missing data" if kind == "gap" else rng.choice(POOR if status == "answered" else ["Other"])
                events.append({"event_id": f"sample-{len(events):06d}", "asked_at": (moment + timedelta(minutes=2 * turn)).isoformat(),
                               "session": session, "source": "sample", "question": question, "status": status,
                               "follow_up": int(turn > 0), "attempts": 1, "seconds": round(rng.lognormvariate(0.6, 0.35), 2),
                               "input_tokens": 1940 + 260 * turn + rng.randrange(-60, 60), "output_tokens": rng.randrange(90, 240),
                               "model": "sample", "sql": "", "helpful": helpful, "reason": reason, "comment": ""})
    return sorted(events, key=lambda e: e["asked_at"])
