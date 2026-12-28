import json
import secrets
import sqlite3

from .db import write

CONDITIONS = ("area", "smoking")


class Refused(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def free_tables(db, restaurant, day, slot, party, ignore_booking=""):
    return db.execute(
        """SELECT t.* FROM tables t
           WHERE t.restaurant = ? AND t.seats >= ?
             AND NOT EXISTS (SELECT 1 FROM bookings b
                             WHERE b.table_id = t.id AND b.day = ? AND b.slot = ? AND b.id <> ?)
           ORDER BY t.seats, t.id""",
        (restaurant, party, day, slot, ignore_booking),
    ).fetchall()


def children_allowed(db, restaurant, slot):
    row = db.execute(
        "SELECT children FROM slots WHERE restaurant = ? AND slot = ?", (restaurant, slot)
    ).fetchone()
    if row is None:
        raise Refused("unknown_slot")
    return bool(row["children"])


def get(db, booking_id):
    row = db.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
    if row is None:
        raise Refused("unknown_booking")
    return row


def book(db, restaurant, day, slot, party, area, smoking, children):
    with write(db):
        if children and not children_allowed(db, restaurant, slot):
            raise Refused("children_not_allowed")
        children_allowed(db, restaurant, slot)
        table = next(
            (
                t
                for t in free_tables(db, restaurant, day, slot, party)
                if t["area"] == area and t["smoking"] == smoking
            ),
            None,
        )
        if table is None:
            raise Refused("full")
        booking_id = secrets.token_urlsafe(9)
        db.execute(
            """INSERT INTO bookings
               (id, restaurant, table_id, day, slot, party, area, smoking, children)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (booking_id, restaurant, table["id"], day, slot, party, area, smoking, children),
        )
    return get(db, booking_id)


def propose(db, booking_id, day=None, slot=None, party=None, children=None):
    """Find a table for the new time and say what would differ. The booking is not touched."""
    with write(db):
        booking = get(db, booking_id)
        day = day or booking["day"]
        slot = slot or booking["slot"]
        party = party or booking["party"]
        children = booking["children"] if children is None else children
        table, differences, outcome = None, [], "proposed"
        if children and not children_allowed(db, booking["restaurant"], slot):
            outcome = "children_not_allowed"
        else:
            children_allowed(db, booking["restaurant"], slot)
            options = free_tables(db, booking["restaurant"], day, slot, party, booking_id)
            table = min(options, key=lambda t: len(_differences(booking, t)), default=None)
            if table is None:
                outcome = "full"
            else:
                differences = _differences(booking, table)
        change_id = secrets.token_urlsafe(9)
        db.execute(
            "INSERT INTO changes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                change_id,
                booking_id,
                booking["version"],
                day,
                slot,
                party,
                children,
                table["id"] if table else None,
                json.dumps(differences),
                outcome,
            ),
        )
    return _change(db, change_id)


def confirm(db, change_id, accepted=()):
    """Apply a proposal only if the guest accepted every difference and nothing moved since."""
    overtaken = False
    with write(db):
        change = _change(db, change_id)
        if change["outcome"] == "confirmed":
            return get(db, change["booking_id"])
        if change["outcome"] != "proposed":
            raise Refused(change["outcome"])
        if {d["condition"] for d in change["differences"]} - set(accepted):
            raise Refused("differences_not_accepted")
        booking = get(db, change["booking_id"])
        table = db.execute("SELECT * FROM tables WHERE id = ?", (change["table_id"],)).fetchone()
        if booking["version"] != change["booking_version"]:
            overtaken = True
        else:
            try:
                db.execute(
                    """UPDATE bookings SET table_id = ?, day = ?, slot = ?, party = ?, children = ?,
                              area = ?, smoking = ?, version = version + 1 WHERE id = ?""",
                    (
                        table["id"],
                        change["day"],
                        change["slot"],
                        change["party"],
                        change["children"],
                        table["area"],
                        table["smoking"],
                        booking["id"],
                    ),
                )
            except sqlite3.IntegrityError:
                overtaken = True
        db.execute(
            "UPDATE changes SET outcome = ? WHERE id = ?",
            ("overtaken" if overtaken else "confirmed", change_id),
        )
    if overtaken:
        raise Refused("overtaken")
    return get(db, change["booking_id"])


def _differences(booking, table):
    return [
        {"condition": c, "from": booking[c], "to": table[c]}
        for c in CONDITIONS
        if booking[c] != table[c]
    ]


def _change(db, change_id):
    row = db.execute("SELECT * FROM changes WHERE id = ?", (change_id,)).fetchone()
    if row is None:
        raise Refused("unknown_change")
    return {**row, "differences": json.loads(row["differences"])}
