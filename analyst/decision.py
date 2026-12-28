"""What to do about the product with the most costly returns, from the same read-only warehouse the analyst uses."""
from __future__ import annotations

from analyst import warehouse
from analyst.decide import Choice, Decision, Input, Test, share_range

WEEKS = 13
REWRITE, INSPECT = 700.0, 2_200.0                  # assumed cost of new sizing advice and of a stock check
SQL = """
SELECT p.product_name, p.category, SUM(s.quantity) AS pairs, SUM(CASE WHEN s.is_returned THEN s.quantity ELSE 0 END) AS returned,
       SUM(s.gross_margin) / NULLIF(SUM(CASE WHEN NOT s.is_returned THEN s.quantity END), 0) AS margin   -- on pairs kept
FROM analytics.fct_sales s JOIN analytics.dim_product p USING (product_id)
WHERE s.order_date > (SELECT MAX(order_date) FROM analytics.fct_sales) - INTERVAL 91 DAY
GROUP BY 1, 2 HAVING SUM(s.quantity) >= 100
"""


def products(db_path=None) -> list[dict]:
    """Products by returns above their category's usual rate, most pairs first."""
    _, rows = warehouse.run(SQL, db_path)
    found = [{"name": n, "category": c, "pairs": int(p), "returned": int(r), "margin": float(m or 0)} for n, c, p, r, m in rows]
    for x in found:
        rest = [y for y in found if y["category"] == x["category"] and y is not x]
        pairs = sum(y["pairs"] for y in rest)
        x["usual"] = sum(y["returned"] for y in rest) / pairs if pairs else 0.0
        x["extra"] = x["returned"] - x["usual"] * x["pairs"]
    return sorted(found, key=lambda x: (-x["extra"], x["name"]))


def build(x: dict) -> Decision:
    low, mid, high = share_range(x["returned"], x["pairs"])
    back = lambda d: x["pairs"] * d.rate
    return Decision(
        f"returns {x['name']}", f"{x['returned'] / x['pairs']:.0%} of {x['name']} pairs come back. What should we do?", "Head of Product",
        "At the weekly trading meeting", f"over {WEEKS} weeks", "Fewer returns, without acting on a chance blip",
        [Input("rate", "Its true return rate", low, mid, high, "share", f"{x['returned']:,} of {x['pairs']:,} pairs in the last 13 weeks; {x['usual']:.0%} is usual for {x['category']}", 3, ceiling=1.0),
         Input("each", "Handling cost of one return", 9, 15, 24, "money"),
         Input("words", "Returns that better sizing advice stops", 0.05, 0.20, 0.38, "share", ceiling=1.0),
         Input("batch", "Returns caused by a faulty batch", 0.01, 0.08, 0.30, "share", ceiling=1.0)],
        [Choice("keep", "Leave it", lambda d: 0.0),
         Choice("words", "Rewrite the sizing advice", lambda d: 0.9 * back(d) * d.words * (d.each + x["margin"]) - REWRITE, REWRITE, 14, "Within a day"),
         Choice("check", "Inspect the stock and pull faulty pairs", lambda d: 0.85 * back(d) * d.batch * (d.each + x["margin"]) - INSPECT, INSPECT, 10, "Not needed"),
         Choice("both", "Do both", lambda d: back(d) * (d.each + x["margin"]) * (0.9 * d.words + 0.85 * d.batch * (1 - d.words)) - REWRITE - INSPECT, REWRITE + INSPECT, 14, "Partly"),
         Choice("stop", "Stop selling it", lambda d: back(d) * d.each - (x["pairs"] - back(d)) * x["margin"], 0, 1, "Within a day")],
        [Test("batch", "Open 40 returned boxes", 120, 2), Test("words", "Show the new advice to half the visitors", 250, 14), Test("each", "Time and cost 50 returns", 150, 3)],
        [("The high rate is just chance", {"rate": -2}), ("A whole batch is faulty", {"batch": 2}), ("Shoppers ignore sizing advice", {"words": -2}), ("Return freight goes up", {"each": 2})],
        ["Sizing advice", "Stock checks", "What we sell"], ["Wrong-size orders", "Faulty pairs shipped"], "Return costs avoided and sales kept",
        ["Season", "free-returns offers", "factory changes"],
        ["Only approved tables are read", "No customer details are shown"],
        ["Clearer sizing advice may shift orders to other sizes, so check stock."], ["Return rate for this product", "Reasons given for returns"])
