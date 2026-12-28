import os
import sqlite3
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import bookings, db

WEB = Path(__file__).parent.parent / "web" / "index.html"
STATUS = {"unknown_booking": 404, "unknown_change": 404, "unknown_slot": 422}

app = FastAPI(title="kept-table")


def path():
    return os.environ.get("KEPT_TABLE_DB", "kept-table.db")


def connection():
    con = db.connect(path())
    try:
        db.seed(con)
        yield con
    finally:
        con.close()


Db = Annotated[sqlite3.Connection, Depends(connection)]
Party = Annotated[int, Field(ge=1, le=20)]
Slot = Annotated[str, Field(pattern=r"^\d\d:\d\d$")]


class NewBooking(BaseModel):
    restaurant: Annotated[str, Field(max_length=80)] = "Olive Yard"
    day: date
    slot: Slot
    party: Party
    area: Literal["indoor", "terrace"]
    smoking: bool = False
    children: bool = False


class NewChange(BaseModel):
    day: date | None = None
    slot: Slot | None = None
    party: Party | None = None
    children: bool | None = None


class Confirmation(BaseModel):
    accept: list[Literal["area", "smoking"]] = []


@app.exception_handler(bookings.Refused)
def refused(_: Request, error: bookings.Refused):
    return JSONResponse({"error": error.code}, status_code=STATUS.get(error.code, 409))


@app.get("/", include_in_schema=False)
def page():
    return FileResponse(WEB)


@app.post("/bookings", status_code=201)
def create(body: NewBooking, con: Db):
    return dict(bookings.book(con, **body.model_dump(exclude={"day"}), day=body.day.isoformat()))


@app.get("/bookings/{booking_id}")
def read(booking_id: str, con: Db):
    return dict(bookings.get(con, booking_id))


@app.post("/bookings/{booking_id}/changes", status_code=201)
def propose(booking_id: str, body: NewChange, con: Db):
    day = body.day.isoformat() if body.day else None
    return bookings.propose(con, booking_id, day, body.slot, body.party, body.children)


@app.post("/changes/{change_id}/confirm")
def confirm(change_id: str, body: Confirmation, con: Db):
    return dict(bookings.confirm(con, change_id, body.accept))
