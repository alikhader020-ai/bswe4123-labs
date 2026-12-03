
import json
import os
import random
import re
import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Optional
from fastapi import FastAPI, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel

app = FastAPI(title="Room Booking Service")
LOG_FILE = "room_booking.log"
FAILURE_RATE = float(os.getenv("FAILURE_RATE", "0.3"))

COURSE_CODE_PATTERN = re.compile(r"^[A-Z]{2,6}[0-9]{3,4}$")
EXAM_ID_PATTERN = re.compile(r"^EX-[A-Z0-9-]{3,20}$")

rooms_db: Dict[str, Dict[str, Any]] = {
    "R101": {"id": "R101", "building": "Main", "capacity": 500, "room_id": "R101"}
}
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


def write_log(request_id: str, event: str, status: int, extra: Optional[Dict[str, Any]] = None) -> None:
    record: Dict[str, Any] = {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "service": "room_booking",
        "request_id": request_id,
        "event": event,
        "status": status,
    }
    if extra:
        record.update(extra)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def error_response(request_id: str, status_code: int, message: str, details: List[str]) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "request_id": request_id,
            "service": "room_booking",
            "error": message,
            "details": details,
            "status": status_code,
        },
    )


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
def create_room(room: RoomCreate, x_request_id: Optional[str] = Header(default=None)):
    req_id = x_request_id or f"req-{uuid.uuid4().hex[:12]}"
    key = room.room_id or room.id
    rooms_db[key] = room.model_dump()
    write_log(req_id, "room_created", 201, {"room_id": key})
    return JSONResponse(status_code=201, content={"request_id": req_id, "status": "created", "room": rooms_db[key]})


@app.get("/rooms")
def list_rooms(x_request_id: Optional[str] = Header(default=None)):
    req_id = x_request_id or f"req-{uuid.uuid4().hex[:12]}"
    write_log(req_id, "rooms_listed", 200, {"count": len(rooms_db)})
    return {"request_id": req_id, "rooms": list(rooms_db.values())}


@app.post("/bookings")
def create_booking(payload: BookingPayload, x_request_id: Optional[str] = Header(default=None)):
    req_id = x_request_id or f"req-{uuid.uuid4().hex[:12]}"
    errors = collect_validation_errors(
        day=payload.day,
        start_hour=payload.start_hour,
        end_hour=payload.end_hour,
        exam_id=payload.exam_id,
        course_code=payload.course_code,
        students=payload.students,
    )
    if errors:
        write_log(req_id, "booking_validation_failed", 422, {"errors": errors})
        return error_response(req_id, 422, "Validation failed", errors)

    if random.random() < FAILURE_RATE:
        write_log(req_id, "simulated_failure", 500, {"failure_rate": FAILURE_RATE})
        return error_response(req_id, 500, "Simulated internal error", ["Transient room service failure"])

    if not rooms_db:
        write_log(req_id, "no_room_available", 409)
        return error_response(req_id, 409, "No room is free", ["No rooms configured or available"])

    booking_id = payload.exam_id or f"BK-{len(bookings_db) + 1}"
    bookings_db[booking_id] = payload.model_dump()
    write_log(req_id, "booking_created", 201, {"booking_id": booking_id})
    return JSONResponse(
        status_code=201,
        content={"request_id": req_id, "booking_id": booking_id, "booking": bookings_db[booking_id]},
    )


@app.get("/bookings")
def list_bookings(x_request_id: Optional[str] = Header(default=None)):
    req_id = x_request_id or f"req-{uuid.uuid4().hex[:12]}"
    write_log(req_id, "bookings_listed", 200, {"count": len(bookings_db)})
    return {"request_id": req_id, "bookings": list(bookings_db.values())}


@app.get("/bookings/{booking_id}")
def get_booking(booking_id: str, x_request_id: Optional[str] = Header(default=None)):
    req_id = x_request_id or f"req-{uuid.uuid4().hex[:12]}"
    if booking_id not in bookings_db:
        write_log(req_id, "booking_not_found", 404, {"booking_id": booking_id})
        return error_response(req_id, 404, "Booking not found", [f"No booking with id {booking_id}"])
    write_log(req_id, "booking_fetched", 200, {"booking_id": booking_id})
    return {"request_id": req_id, "booking": bookings_db[booking_id]}


@app.put("/bookings/{booking_id}")
def update_booking(booking_id: str, payload: BookingPayload, x_request_id: Optional[str] = Header(default=None)):
    req_id = x_request_id or f"req-{uuid.uuid4().hex[:12]}"
    errors = collect_validation_errors(
        day=payload.day,
        start_hour=payload.start_hour,
        end_hour=payload.end_hour,
        exam_id=payload.exam_id or booking_id,
        course_code=payload.course_code,
        students=payload.students,
    )
    if errors:
        write_log(req_id, "booking_update_validation_failed", 422, {"errors": errors})
        return error_response(req_id, 422, "Validation failed", errors)

    bookings_db[booking_id] = payload.model_dump()
    write_log(req_id, "booking_updated", 200, {"booking_id": booking_id})
    return {"request_id": req_id, "booking_id": booking_id, "booking": bookings_db[booking_id]}


@app.delete("/bookings/{booking_id}")
def delete_booking(booking_id: str, x_request_id: Optional[str] = Header(default=None)):
    req_id = x_request_id or f"req-{uuid.uuid4().hex[:12]}"
    if booking_id not in bookings_db:
        write_log(req_id, "booking_delete_not_found", 404, {"booking_id": booking_id})
        return error_response(req_id, 404, "Booking not found", [f"No booking with id {booking_id}"])
    deleted = bookings_db.pop(booking_id)
    write_log(req_id, "booking_deleted", 200, {"booking_id": booking_id})
    return {"request_id": req_id, "deleted": deleted}
