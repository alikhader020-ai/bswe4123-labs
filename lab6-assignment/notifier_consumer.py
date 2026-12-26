import json
import logging
import os
import random
import time
import pika

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "localhost")
EXCHANGE_NAME = os.getenv("EXAM_EXCHANGE", "exams.events")
QUEUE_NAME = "exam.notifier.queue"
DLQ_NAME = "exam.notifier.dlq"
FAIL_RATE = float(os.getenv("FAIL_RATE", "0.30"))
WORKER_ID = os.getenv("WORKER_ID", "notifier-1")
OUTBOX_PATH = os.getenv("OUTBOX_PATH", "outbox_emails.txt")
SEEN_PATH = os.getenv("SEEN_PATH", "notifier_seen.json")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(WORKER_ID)


def load_seen() -> set:
    if not os.path.exists(SEEN_PATH):
        return set()
    with open(SEEN_PATH, "r", encoding="utf-8") as f:
        return set(json.load(f))


def save_seen(seen: set) -> None:
    with open(SEEN_PATH, "w", encoding="utf-8") as f:
        json.dump(sorted(seen), f)


def get_retry_count(props: pika.BasicProperties) -> int:
    headers = props.headers or {}
    return int(headers.get("x-retry-count", 0))


def publish_dlq(channel, body: bytes, props: pika.BasicProperties, reason: str) -> None:
    headers = dict(props.headers or {})
    headers["x-dlq-reason"] = reason
    channel.basic_publish(
        exchange="",
        routing_key=DLQ_NAME,
        body=body,
        properties=pika.BasicProperties(delivery_mode=2, headers=headers, message_id=props.message_id),
    )


def main():
    seen = load_seen()
    conn = pika.BlockingConnection(pika.ConnectionParameters(host=RABBITMQ_HOST))
    ch = conn.channel()

    ch.exchange_declare(exchange=EXCHANGE_NAME, exchange_type="topic", durable=True)
    ch.queue_declare(queue=QUEUE_NAME, durable=True)
    ch.queue_declare(queue=DLQ_NAME, durable=True)
    ch.queue_bind(exchange=EXCHANGE_NAME, queue=QUEUE_NAME, routing_key="exam.scheduled")
    ch.basic_qos(prefetch_count=1)

    def callback(ch, method, props, body):
        retry_count = get_retry_count(props)
        try:
            event = json.loads(body.decode("utf-8"))
            msg_id = event.get("message_id") or props.message_id
            data = event["data"]
            exam_id = data["exam_id"]
            course_code = data["course_code"]
            exam_date = data["exam_date"]
            if not msg_id:
                raise ValueError("missing message_id")
        except Exception as exc:
            log.error("malformed message -> DLQ reason=%s", exc)
            publish_dlq(ch, body, props, f"malformed:{exc}")
            ch.basic_ack(delivery_tag=method.delivery_tag)
            return

        if msg_id in seen:
            log.info("duplicate skipped worker=%s message_id=%s", WORKER_ID, msg_id)
            ch.basic_ack(delivery_tag=method.delivery_tag)
            return

        if random.random() < FAIL_RATE:
            next_retry = retry_count + 1
            if next_retry >= 3:
                log.warning("max retries reached -> DLQ worker=%s message_id=%s exam_id=%s", WORKER_ID, msg_id, exam_id)
                publish_dlq(ch, body, props, "max_retries_exceeded")
                ch.basic_ack(delivery_tag=method.delivery_tag)
                return

            delay = 0.5 * (2 ** (next_retry - 1))
            log.warning("transient failure attempt=%d backoff=%.1fs worker=%s message_id=%s", next_retry, delay, WORKER_ID, msg_id)
            time.sleep(delay)
            headers = dict(props.headers or {})
            headers["x-retry-count"] = next_retry
            ch.basic_publish(
                exchange="",
                routing_key=QUEUE_NAME,
                body=body,
                properties=pika.BasicProperties(delivery_mode=2, headers=headers, message_id=msg_id),
            )
            ch.basic_ack(delivery_tag=method.delivery_tag)
            return

        with open(OUTBOX_PATH, "a", encoding="utf-8") as f:
            f.write(f"worker={WORKER_ID} message_id={msg_id} exam_id={exam_id} course={course_code} date={exam_date}\n")

        seen.add(msg_id)
        save_seen(seen)
        ch.basic_ack(delivery_tag=method.delivery_tag)
        log.info("notified worker=%s message_id=%s exam_id=%s", WORKER_ID, msg_id, exam_id)

    ch.basic_consume(queue=QUEUE_NAME, on_message_callback=callback)
    log.info("started %s waiting for