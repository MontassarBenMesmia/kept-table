# kept-table

A guest books an indoor table, moves the booking to another day, and is seated on the terrace. The app said "confirmed" and nobody lied: the edit found a free table and never compared it with what the guest had asked for.

kept-table is a small booking service that treats a change as an offer. It finds a table for the new time, lists every condition that would differ, and moves the booking only after the guest accepts those differences. Until then the original table stays theirs.

| English | العربية |
| - | - |
| ![Changing a booking: seating goes from indoor to terrace and needs approval](docs/change-en.png) | ![The same screen in Arabic, right to left](docs/change-ar.png) |

## Result

`python proof/replay.py` makes the same 1,000 random changes (five simulated months, 200 changes each) in two ways. Afterwards it reads the tables directly and counts bookings whose seating, smoking or children condition is no longer true.

| | Moved | Asked the guest | Refused | Lost a condition silently |
| - | - | - | - | - |
| Shortcut: first table that is big enough | 981 | 0 | 19 | 685 |
| kept-table | 370 | 517 | 113 | 0 |

The data is invented and deliberately hard: one restaurant, three quarters of guests wanting one of three indoor non-smoking tables. The 685 shows how the shortcut fails under pressure. It is not an estimate for a real restaurant.

## Run it

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev]"        # Windows: .venv\Scripts\pip
.venv/bin/uvicorn kept_table.api:app     # then open http://localhost:8000
.venv/bin/pytest
.venv/bin/python -m kept_table.report kept-table.db 2027-01-01 2027-01-31
```

The report is three SQL queries for the restaurant: what happened to change requests, which conditions could not be kept and at what time, and which evenings ran out of indoor tables.

## Decisions

- **The conditions live on the booking**, not only on the table. That is what makes a comparison possible.
- **Fewest differences first, then the smallest table.** A bigger indoor table beats a terrace table of the right size.
- **A proposal remembers the booking version.** If the booking changed in the meantime, the old proposal is refused.
- **The database decides who gets the last table.** A unique constraint on table, day and time settles a race between two guests, and the loser keeps their original booking. A test runs both confirmations at the same moment.
- **Rules are checked before confirming.** If children are not admitted at the new time, the guest reads it on the phone and not at the door.

## Limits

- Accepting is only as good as the screen that asks. A client could send the acceptance without showing the difference.
- Whoever has the booking reference can change the booking. A real app needs sign-in, rate limits and payment handling.
- SQLite with one writer at a time suits a demo. PostgreSQL has the same kind of constraint, but I have not run it there.
- Restaurants do not join tables or set durations here, and opening the demo page writes sample bookings.

Built by Montassar Ben Mesmia with AI assistance (Claude Code) for code, tests and text.
