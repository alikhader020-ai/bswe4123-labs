from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import httpx
import json
import os
import pika

app = FastAPI(title="Exam Scheduler Service")

ROOM_SERVICE_URL = os.getenv("ROOM_SERVICE_URL", "http://room_booking:8001")
RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "rabbitmq")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))
RABBITMQ_USER = os.getenv("RABBITMQ_DEFAULT_USER", "guest")
RABBITMQ_PASS = os.getenv("RABBITMQ_DEFAULT_PASS", "guest")
EXAM_EXCHANGE = os.getenv("EXAM_EXCHANGE", "exams.events")


class ExamRequest(BaseModel):
    exam_id: str
    course: str
    room_id: str
    slot: str


def publish_event(payload: dict):
    creds = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS)
    params = pika.ConnectionParameters(host=RABBITMQ_HOST, port=RABBITMQ_PORT, credentials=creds)
    conn = pika.BlockingConnection(params)
    ch = conn.channel()
    ch.exchange_declare(exchange=EXAM_EXCHANGE, exchange_type="topic", durable=True)
    ch.basic_publish(
        exchange=EXAM_EXCHANGE,
        routing_key="exam.scheduled",
        body=json.dumps(payload).encode("utf-8"),
        properties=pika.BasicProperties(delivery_mode=2),
    )
    conn.close()


@app.get("/health/live")
def health_live():
    return {"status": "live"}


@app.get("/health/ready")
def health_ready():
    try:
        with httpx.Client(timeout=2.0) as client:
            r = client.get(f"{ROOM_SERVICE_URL}/health/ready")
            r.raise_for_status()
        creds = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS)
        params = pika.ConnectionParameters(
            host=RABBITMQ_HOST,
            port=RABBITMQ_PORT,
            credentials=creds,
            connection_attempts=1,
            socket_timeout=2,
        )
        conn = pika.BlockingConnection(params)
        conn.close()
        return {"status": "ready"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Not ready: {exc}")


@app.post("/exams")
def schedule_exam(req: ExamRequest):
    try:
        with httpx.Client(timeout=3.0) as client:
            res = client.post(
                f"{ROOM_SERVICE_URL}/bookings",
                json={"exam_id": req.exam_id, "room_id": req.room_id, "slot": req.slot},
            )
            if res.status_code >= 400:
                raise HTTPException(status_code=res.status_code, detail=res.text)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Room service unavailable: {exc}")

    event = req.model_dump()
    publish_event(event)
    return {"scheduled": True, "exam": event}