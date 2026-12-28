"""Replay the same random date changes through a common shortcut and through kept-table."""

import random
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from kept_table import bookings, db  # noqa: E402

DAYS = [f"2027-01-{d:02}" for d in range(1, 29)]
SLOTS = ["16:15", "18:15", "20:15", "22:15"]


def fill(con, rng):
    ids = []
    for _ in range(620):
        area, children = rng.choice(["indoor", "indoor", "indoor", "terrace"]), rng.random() < 0.25
        slot = rng.choice(SLOTS[:2] if children else SLOTS)
        try:
            b = bookings.book(
                con, "Olive Yard", rng.choice(DAYS), slot, rng.randint(1, 6), area, False, children
            )
            ids.append(b["id"])
        except bookings.Refused:
            pass
    return ids


def shortcut(con, booking_id, day, slot):
    """Take the first table that is big enough and call it done. Nobody compares the conditions."""
    b = bookings.get(con, booking_id)
    options = bookings.free_tables(con, b["restaurant"], day, slot, b["party"], booking_id)
    if not options:
        return "refused"
    con.execute(
        "UPDATE bookings SET table_id = ?, day = ?, slot = ? WHERE id = ?",
        (options[0]["id"], day, slot, booking_id),
    )
    return "moved"


def kept(con, booking_id, day, slot):
    change = bookings.propose(con, booking_id, day, slot)
    if change["outcome"] != "proposed":
        return "refused"
    if change["differences"]:
        return "asked the guest"
    bookings.confirm(con, change["id"])
    return "moved"


def broken_promises(con):
    """Read the tables themselves, so the check does not trust either method's own answer."""
    return con.execute(
        """SELECT COUNT(*) FROM bookings b
           JOIN tables t ON t.id = b.table_id
           JOIN slots s ON s.restaurant = b.restaurant AND s.slot = b.slot
           WHERE t.area <> b.area OR t.smoking <> b.smoking OR s.children < b.children"""
    ).fetchone()[0]


def run(method, seed):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        con = db.connect(Path(folder) / "replay.db")
        db.seed(con)
        rng = random.Random(seed)
        ids = fill(con, rng)
        assert broken_promises(con) == 0
        moved = rng.sample(ids, 200)
        results = Counter(method(con, i, rng.choice(DAYS), rng.choice(SLOTS)) for i in moved)
        broken = broken_promises(con)
        con.close()
    return results, broken


if __name__ == "__main__":
    for method in (shortcut, kept):
        total, broken = Counter(), 0
        for seed in range(5):
            results, lost = run(method, seed)
            total += results
            broken += lost
        print(f"{method.__name__:9} {dict(total)}  bookings that lost a condition: {broken}")
