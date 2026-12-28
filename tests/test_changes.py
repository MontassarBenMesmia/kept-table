import threading

import pytest
from fastapi.testclient import TestClient

from kept_table import bookings, db
from kept_table.api import app
from kept_table.report import report

DAY, NEXT = "2027-01-14", "2027-01-15"


@pytest.fixture
def con(tmp_path, monkeypatch):
    monkeypatch.setenv("KEPT_TABLE_DB", str(tmp_path / "t.db"))
    con = db.connect(tmp_path / "t.db")
    db.seed(con)
    yield con
    con.close()


def book(con, day=DAY, slot="20:15", party=2, area="indoor", smoking=False, children=False):
    return bookings.book(con, "Olive Yard", day, slot, party, area, smoking, children)


def fill_indoor(con, day):
    for party in (2, 4, 6):
        book(con, day=day, party=party)


def test_moving_to_a_free_day_keeps_the_same_conditions(con):
    b = book(con)
    change = bookings.propose(con, b["id"], day=NEXT)
    assert (change["outcome"], change["differences"]) == ("proposed", [])
    after = bookings.confirm(con, change["id"])
    assert (after["day"], after["area"], after["smoking"]) == (NEXT, "indoor", 0)


def test_losing_the_indoor_table_is_shown_and_needs_a_yes(con):
    b = book(con)
    fill_indoor(con, NEXT)
    change = bookings.propose(con, b["id"], day=NEXT)
    assert change["differences"] == [{"condition": "area", "from": "indoor", "to": "terrace"}]
    with pytest.raises(bookings.Refused, match="differences_not_accepted"):
        bookings.confirm(con, change["id"])
    assert dict(bookings.get(con, b["id"])) == dict(b)
    assert bookings.confirm(con, change["id"], ["area"])["area"] == "terrace"


def test_fewest_differences_win_over_the_smallest_table(con):
    b = book(con)
    book(con, day=NEXT, party=2)
    change = bookings.propose(con, b["id"], day=NEXT)
    assert change["differences"] == []


def test_a_full_evening_leaves_the_booking_alone(con):
    b = book(con, party=6)
    book(con, day=NEXT, party=6)
    book(con, day=NEXT, party=6, area="terrace", smoking=True)
    change = bookings.propose(con, b["id"], day=NEXT)
    assert change["outcome"] == "full"
    with pytest.raises(bookings.Refused, match="full"):
        bookings.confirm(con, change["id"])
    assert dict(bookings.get(con, b["id"])) == dict(b)


def test_children_rule_is_checked_before_confirming_not_at_the_door(con):
    b = book(con, slot="18:15", children=True)
    assert bookings.propose(con, b["id"], slot="20:15")["outcome"] == "children_not_allowed"
    assert bookings.propose(con, b["id"], slot="16:15")["outcome"] == "proposed"


def test_an_old_proposal_cannot_overwrite_a_newer_change(con):
    b = book(con)
    old = bookings.propose(con, b["id"], day=NEXT)
    new = bookings.propose(con, b["id"], slot="22:15")
    bookings.confirm(con, new["id"])
    with pytest.raises(bookings.Refused, match="overtaken"):
        bookings.confirm(con, old["id"])
    assert bookings.get(con, b["id"])["slot"] == "22:15"


def test_confirming_twice_is_one_change(con):
    b = book(con)
    change = bookings.propose(con, b["id"], day=NEXT)
    bookings.confirm(con, change["id"])
    assert bookings.confirm(con, change["id"])["version"] == 2


def test_two_guests_racing_for_the_last_table(con, tmp_path):
    guests = [book(con, party=5), book(con, party=5, day="2027-01-16")]
    changes = [bookings.propose(con, g["id"], day=NEXT) for g in guests]
    assert changes[0]["table_id"] == changes[1]["table_id"]
    results, start = [], threading.Barrier(2)

    def go(change):
        own = db.connect(tmp_path / "t.db")
        start.wait()
        try:
            bookings.confirm(own, change["id"])
            results.append("confirmed")
        except bookings.Refused as error:
            results.append(error.code)
        finally:
            own.close()

    threads = [threading.Thread(target=go, args=(c,)) for c in changes]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results) == ["confirmed", "overtaken"]


def test_http_flow_and_errors(con):
    with TestClient(app) as http:
        body = {"day": DAY, "slot": "20:15", "party": 2, "area": "indoor"}
        booking = http.post("/bookings", json=body).json()
        fill_indoor(con, NEXT)
        change = http.post(f"/bookings/{booking['id']}/changes", json={"day": NEXT}).json()
        url = f"/changes/{change['id']}/confirm"
        refused = http.post(url, json={})
        assert (refused.status_code, refused.json()) == (409, {"error": "differences_not_accepted"})
        assert http.post(url, json={"accept": ["area"]}).json()["area"] == "terrace"
        assert http.get("/bookings/nope").status_code == 404
        assert http.post("/bookings", json={**body, "slot": "03:00"}).status_code == 422
        assert http.post("/bookings", json={**body, "party": 0}).status_code == 422


def test_report_counts_what_could_not_be_kept(con):
    b = book(con)
    fill_indoor(con, NEXT)
    first = bookings.propose(con, b["id"], day=NEXT)
    bookings.propose(con, b["id"], day=NEXT)
    bookings.confirm(con, first["id"], ["area"])
    outcomes, lost, full = ([tuple(r) for r in rows] for rows in report(con, NEXT, NEXT).values())
    assert outcomes == [("confirmed", 1), ("proposed", 1)]
    assert lost == [("20:15", "area", "indoor", 2, 1)]
    assert full == [(NEXT, "20:15", 3, 3)]
