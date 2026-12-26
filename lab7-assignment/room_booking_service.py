from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="Room Booking Service")

ROOMS = {"R101": 40, "R102": 60, "R201": 100}
BOOKINGS: dict[str, dict] = {}


class BookingRequest(BaseModel):
    exam_id: str
    room_id: str
    slot: str


@app.get("/health/live")
def health_live():
    return {"status": "live"}


@app.get("/health/ready")
def health_ready():
    return {"status": "ready", "service": "room_booking"}


@app.post("/bookings")
def create_booking(req: BookingRequest):
    if req.room_id not in ROOMS:
        raise HTTPException(status_code=404, detail="Room not found")
    key = f"{req.room_id}:{req.slot}"
    if key in BOOKINGS:
        raise HTTPException(status_code=409, detail="Room already booked for this slot")
    BOOKINGS[key] = req.model_dump()
    return {"booked": True, "booking": BOOKINGS[key]}