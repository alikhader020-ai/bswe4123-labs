import asyncio
import hashlib
import os
import time
from typing import Dict, Set
import httpx
from fastapi import FastAPI, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field

COURSES_URL = os.getenv("COURSES_URL", "http://localhost:8001")
TIMEOUT = float(os.getenv("COURSES_TIMEOUT", "2.0"))
LOSE_FIRST_REPLY = os.getenv("LOSE_FIRST_REPLY")

app = FastAPI(title="Enrollment Service")
seen_request_ids: Set[str] = set()
courses_api = httpx.Client(base_url=COURSES_URL, timeout=TIMEOUT)


@app.middleware("http")
async def lose_first_reply(request: Request, call_next):
    response = await call_next(request)
    rid = request.headers.get("X-Request-ID")
    if LOSE_FIRST_REPLY == "1" and request.method == "POST" and rid and rid not in seen_request_ids:
        seen_request_ids.add(rid)
        await asyncio.sleep(3)
    return response


class EnrollmentRequest(BaseModel):
    student_id: str = Field(pattern=r"^\d{9}$", examples=["120201234"])
    course_code: str = Field(pattern=r"^[A-Z]{4}\d{4}$", examples=["BSWE4321"])


enrollments: Dict[str, Set[str]] = {}
saved_replies: Dict[str, dict] = {}


def fetch_course(code: str) -> dict:
    start = time.perf_counter()
    try:
        reply = courses_api.get(f"/courses/{code}", headers={"X-Request-ID": f"sub-{code}"})
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="The Courses Service did not answer in time")
    except httpx.ConnectError:
        raise HTTPException(status_code=503, detail="The Courses Service is unavailable")

    _ = round((time.perf_counter() - start) * 1000, 1)
    if reply.status_code == 404:
        raise HTTPException(status_code=404, detail=f"Course {code} not found")
    if reply.status_code >= 500:
        raise HTTPException(status_code=502, detail="The Courses Service failed to answer correctly")
    return reply.json()


@app.get("/config")
def config():
    return {
        "courses_url": COURSES_URL,
        "timeout_seconds": TIMEOUT,
        "lose_first_reply": LOSE_FIRST_REPLY,
    }


@app.post("/enrollments", status_code=201)
def enroll(
    request: EnrollmentRequest,
    response: Response,
    idempotency_key: str | None = Header(default=None, min_length=8, max_length=64),
):
    fingerprint = hashlib.sha256(request.model_dump_json().encode()).hexdigest()

    if idempotency_key and idempotency_key in saved_replies:
        saved = saved_replies[idempotency_key]
        if saved["fingerprint"] != fingerprint:
            raise HTTPException(
                status_code=422,
                detail="This Idempotency-Key was already used for a different request",
            )
        response.headers["Idempotent-Replayed"] = "true"
        return saved["body"]

    course = fetch_course(request.course_code)

    taken = sum(request.course_code in codes for codes in enrollments.values())
    if taken >= course["capacity"]:
        raise HTTPException(status_code=409, detail="The course is full")

    codes = enrollments.setdefault(request.student_id, set())
    if request.course_code in codes:
        raise HTTPException(status_code=409, detail="The student is already enrolled")

    codes.add(request.course_code)
    body = {"student_id": request.student_id, "course": course}

    if idempotency_key:
        saved_replies[idempotency_key] = {"fingerprint": fingerprint, "body": body}

    return body


@app.get("/students/{student_id}/schedule")
def schedule(student_id: str):
    codes = sorted(enrollments.get(student_id, set()))
    courses = [fetch_course(code) for code in codes]
    return {"student_id": student_id, "courses": courses}
