import json
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Dict, List

import pika
from fastapi import FastAPI
from pydantic import BaseModel

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "localhost")
EXCHANGE_NAME = os.getenv("EXAM_EXCHANGE", "exams.events")
ROUTING_KEY = "exam.scheduled"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("scheduler")

app = FastAPI(title="Exam Scheduler Service")
SCHEDULED_EXAMS: Dict[str, dict] = {}
PENDING_OUTBOX: List[dict] = []


class ExamCreate(BaseModel):
    exam_id: str
    course_code: str
    exam_date: str


def publish_event(event: dict) -> bool:
    body = json.dumps(event).encode("utf-8")
    try:
        conn = pika.BlockingConnection(pika.ConnectionParameters(host=RABBITMQ_HOST))
        ch = conn.channel()
        ch.exchange_declare(exchange=EXCHANGE_NAME, exchange_type="topic", durable=True)
        ch.basic_publish(
            exchange=EXCHANGE_NAME,
            routing_key=ROUTING_KEY,
            body=body,
            properties=pika.BasicProperties(
                delivery_mode=2,
                content_type="application/json",
                message_id=event["message_id"],
            ),
        )
        conn.close()
        return True
    except Exception as exc:
        log.error("broker unavailable, keeping exam scheduled message_id=%s error=%s", event["message_id"], exc)
        return False


@app.post("/exams")
def schedule_exam(payload: ExamCreate):
    exam_record = payload.model_dump()
    SCHEDULED_EXAMS[payload.exam_id] = exam_record

    event = {
        "message_id": str(uuid.uuid4()),
        "event_type": ROUTING_KEY,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "data": exam_record,
    }

    published = publish_event(event)
    if not published:
        PENDING_OUTBOX.append(event)

    return {
        "status": "scheduled",
        "published": published,
        "message_id": event["message_id"],
        "exam": exam_record,
    }


@app.get("/exams")
def list_exams():
    return {"count": len(SCHEDULED_EXAMS), "exams": list(SCHEDULED_EXAMS.values())}