"""What the booking changes of one period say about the restaurant."""

import sys

from . import db

QUERIES = {
    "Changes by outcome": """
        SELECT outcome, COUNT(*) AS changes FROM changes
        WHERE day BETWEEN ? AND ? GROUP BY outcome ORDER BY changes DESC, outcome""",
    "Conditions we could not keep, by time": """
        SELECT c.slot, d.value ->> 'condition' AS condition, d.value ->> 'from' AS wanted,
               COUNT(*) AS offers, SUM(c.outcome = 'confirmed') AS accepted
        FROM changes c, json_each(c.differences) d
        WHERE c.day BETWEEN ? AND ? GROUP BY 1, 2, 3 ORDER BY offers DESC, 1""",
    "Evenings where indoor tables ran out": """
        SELECT b.day, b.slot, COUNT(*) AS taken,
               (SELECT COUNT(*) FROM tables WHERE area = 'indoor' AND smoking = 0) AS indoor_tables
        FROM bookings b JOIN tables t ON t.id = b.table_id
        WHERE t.area = 'indoor' AND t.smoking = 0 AND b.day BETWEEN ? AND ?
        GROUP BY b.day, b.slot HAVING taken = indoor_tables ORDER BY b.day, b.slot""",
}


def report(con, first, last):
    return {title: con.execute(sql, (first, last)).fetchall() for title, sql in QUERIES.items()}


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("usage: python -m kept_table.report DATABASE FIRST_DAY LAST_DAY")
    con = db.connect(sys.argv[1])
    db.seed(con)
    for title, rows in report(con, *sys.argv[2:]).items():
        print(f"\n{title}")
        for row in rows or ["nothing"]:
            print(
                "  "
                + (row if isinstance(row, str) else "  ".join(f"{k}={row[k]}" for k in row.keys()))
            )
