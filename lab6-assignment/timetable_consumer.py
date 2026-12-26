import json
import logging
import os
import pika

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "localhost")
EXCHANGE_NAME = os.getenv("EXAM_EXCHANGE", "exams.events")
QUEUE_NAME = "exam.timetable.queue"
DLQ_NAME = "exam.timetable.dlq"
TIMETABLE_PATH = os.getenv("TIMETABLE_PATH", "timetable.json")
SEEN_PATH = os.getenv("SEEN_PATH", "timetable_seen.json")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("timetable")


def load_json(path: str, default):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: str, data) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def main():
    timetable = load_json(TIMETABLE_PATH, {})
    seen = set(load_json(SEEN_PATH, []))

    conn = pika.BlockingConnection(pika.ConnectionParameters(host=RABBITMQ_HOST))
    ch = conn.channel()

    ch.exchange_declare(exchange=EXCHANGE_NAME, exchange_type="topic", durable=True)
    ch.queue_declare(queue=QUEUE_NAME, durable=True)
    ch.queue_declare(queue=DLQ_NAME, durable=True)
    ch.queue_bind(exchange=EXCHANGE_NAME, queue=QUEUE_NAME, routing_key="exam.scheduled")
    ch.basic_qos(prefetch_count=1)

    def callback(ch, method, props, body):
        try:
            event = json.loads(body.decode("utf-8"))
            msg_id = event.get("message_id") or props.message_id
            data = event["data"]
            exam_id = data["exam_id"]
            exam_date = data["exam_date"]
            if not msg_id:
                raise ValueError("missing message_id")
        except Exception as exc:
            log.error("malformed timetable message -> DLQ reason=%s", exc)
            ch.basic_publish(
                exchange="",
                routing_key=DLQ_NAME,
                body=body,
                properties=pika.BasicProperties(delivery_mode=2),
            )
            ch.basic_ack(delivery_tag=method.delivery_tag)
            return

        if msg_id in seen:
            ch.basic_ack(delivery_tag=method.delivery_tag)
            return

        day_exams = timetable.setdefault(exam_date, [])
        if not any(item.get("exam_id") == exam_id for item in day_exams):
            day_exams.append(data)
            save_json(TIMETABLE_PATH, timetable)

        seen.add(msg_id)
        save_json(SEEN_PATH, sorted(seen))
        ch.basic_ack(delivery_tag=method.delivery_tag)
        log.info("timetable updated message_id=%s exam_id=%s date=%s", msg_id, exam_id, exam_date)

    ch.basic_consume(queue=QUEUE_NAME, on_message_callback=callback)
    log.info("started timetable consumer")
    ch.start_consuming()


if __name__ == "__main__":
    main()