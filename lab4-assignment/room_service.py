
import re
from datetime import date
from typing import Any, Dict, List, Optional
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

app = FastAPI(title="Room Booking Service")

COURSE_CODE_PATTERN = re.compile(r"^[A-Z]{2,6}[0-9]{3,4}$")
EXAM_ID_PATTERN = re.compile(r"^EX-[A-Z0-9-]{3,20}$")

rooms_db: Dict[str, Dict[str, Any]] = {}
bookings_db: Dict[str, Dict[str, Any]] = {}


class RoomCreate(BaseModel):
    id: str
    building: str
    capacity: int
    room_id: Optional[str] = None


class BookingPayload(BaseModel):
    exam_id: Optional[str] = None
    course_code: Optional[str] = None
    day: str
    start_hour: int
    end_hour: int
    students: Optional[int] = None
    room_id: Optional[str] = None
    purpose: Optional[str] = None


def collect_validation_errors(
    day: str,
    start_hour: int,
    end_hour: int,
    exam_id: Optional[str] = None,
    course_code: Optional[str] = None,
    students: Optional[int] = None,
) -> List[str]:
    errors: List[str] = []

    if course_code is not None and not COURSE_CODE_PATTERN.match(course_code):
        errors.append("course_code must match pattern ^[A-Z]{2,6}[0-9]{3,4}$")

    if exam_id is not None and not EXAM_ID_PATTERN.match(exam_id):
        errors.append("exam_id must match pattern ^EX-[A-Z0-9-]{3,20}$")

    if not (0 <= start_hour <= 23 and 0 <= end_hour <= 23):
        errors.append("start_hour and end_hour must be between 0 and 23")
    elif end_hour <= start_hour:
        errors.append("end_hour must be after start_hour")

    if students is not None and not (1 <= students <= 500):
        errors.append("students must be between 1 and 500")

    try:
        parsed_day = date.fromisoformat(day)
        if parsed_day < date.today():
            errors.append("day must not be in the past")
    except ValueError:
        errors.append("day must be a valid date in YYYY-MM-DD format")

    return errors


@app.post("/rooms")
def create_room(room: RoomCreate):
    key = room.room_id or room.id
    rooms_db[key] = room.model_dump()
    return {"status": "created", "room": rooms_db[key]}


@app.get("/rooms")
def list_rooms():
    return {"rooms": list(rooms_db.values())}


@app.post("/bookings")
def create_booking(payload: BookingPayload):
    errors = collect_validation_errors(
        day=payload.day,
        start_hour=payload.start_hour,
        end_hour=payload.end_hour,
        exam_id=payload.exam_id,
        course_code=payload.course_code,
        students=payload.students,
    )
    if errors:
        return JSONResponse(
            status_code=422,
            content={"error": "Validation failed", "details": errors},
        )

    booking_id = payload.exam_id or f"BK-{len(bookings_db) + 1}"
    bookings_db[booking_id] = payload.model_dump()
    return JSONResponse(
        status_code=201,
        content={"booking_id": booking_id, "booking": bookings_db[booking_id]},
    )


@app.get("/bookings")
def list_bookings():
    return {"bookings": list(bookings_db.values())}


@app.get("/bookings/{booking_id}")
def get_booking(booking_id: str):
    if booking_id not in bookings_db:
        return JSONResponse(status_code=404, content={"error": "Booking not found"})
    return bookings_db[booking_id]


@app.put("/bookings/{booking_id}")
def update_booking(booking_id: str, payload: BookingPayload):
    errors = collect_validation_errors(
        day=payload.day,
        start_hour=payload.start_hour,
        end_hour=payload.end_hour,
        exam_id=payload.exam_id or booking_id,
        course_code=payload.course_code,
        students=payload.students,
    )
    if errors:
        return JSONResponse(
            status_code=422,
            content={"error": "Validation failed", "details": errors},
        )

    bookings_db[booking_id] = payload.model_dump()
    return {"booking_id": booking_id, "booking": bookings_db[booking_id]}


@app.delete("/bookings/{booking_id}")
def delete_booking(booking_id: str):
    if booking_id not in bookings_db:
        return JSONResponse(status_code=404, content={"error": "Booking not found"})
    deleted = bookings_db.pop(booking_id)
    return {"deleted": deleted}
