import sqlite3
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS tables (
    id INTEGER PRIMARY KEY,
    restaurant TEXT NOT NULL,
    area TEXT NOT NULL CHECK (area IN ('indoor', 'terrace')),
    smoking INTEGER NOT NULL CHECK (smoking IN (0, 1)),
    seats INTEGER NOT NULL CHECK (seats > 0)
);
CREATE TABLE IF NOT EXISTS slots (
    restaurant TEXT NOT NULL,
    slot TEXT NOT NULL,
    children INTEGER NOT NULL CHECK (children IN (0, 1)),
    PRIMARY KEY (restaurant, slot)
);
CREATE TABLE IF NOT EXISTS bookings (
    id TEXT PRIMARY KEY,
    restaurant TEXT NOT NULL,
    table_id INTEGER NOT NULL REFERENCES tables (id),
    day TEXT NOT NULL,
    slot TEXT NOT NULL,
    party INTEGER NOT NULL CHECK (party > 0),
    area TEXT NOT NULL CHECK (area IN ('indoor', 'terrace')),
    smoking INTEGER NOT NULL CHECK (smoking IN (0, 1)),
    children INTEGER NOT NULL CHECK (children IN (0, 1)),
    version INTEGER NOT NULL DEFAULT 1,
    UNIQUE (table_id, day, slot)
);
CREATE TABLE IF NOT EXISTS changes (
    id TEXT PRIMARY KEY,
    booking_id TEXT NOT NULL REFERENCES bookings (id),
    booking_version INTEGER NOT NULL,
    day TEXT NOT NULL,
    slot TEXT NOT NULL,
    party INTEGER NOT NULL,
    children INTEGER NOT NULL,
    table_id INTEGER REFERENCES tables (id),
    differences TEXT NOT NULL,
    outcome TEXT NOT NULL
        CHECK (outcome IN ('proposed', 'confirmed', 'full', 'children_not_allowed', 'overtaken'))
);
"""


def connect(path):
    db = sqlite3.connect(path, timeout=10, isolation_level=None, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


@contextmanager
def write(db):
    """Take the write lock first, so nothing read inside can change before the commit."""
    db.execute("BEGIN IMMEDIATE")
    try:
        yield db
    except BaseException:
        db.execute("ROLLBACK")
        raise
    db.execute("COMMIT")


def seed(db):
    """One invented restaurant. Indoor tables are scarce, which is when conditions get lost."""
    db.executescript(SCHEMA)
    if db.execute("SELECT 1 FROM tables").fetchone():
        return
    db.executemany(
        "INSERT INTO tables (restaurant, area, smoking, seats) VALUES ('Olive Yard', ?, ?, ?)",
        [
            ("indoor", 0, 2),
            ("indoor", 0, 4),
            ("indoor", 0, 6),
            ("indoor", 1, 4),
            ("terrace", 0, 2),
            ("terrace", 0, 4),
            ("terrace", 1, 4),
            ("terrace", 1, 6),
        ],
    )
    db.executemany(
        "INSERT INTO slots (restaurant, slot, children) VALUES ('Olive Yard', ?, ?)",
        [("16:15", 1), ("18:15", 1), ("20:15", 0), ("22:15", 0)],
    )
