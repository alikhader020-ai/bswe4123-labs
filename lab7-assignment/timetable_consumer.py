import json
import os
import time
import pika

RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "rabbitmq")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))
RABBITMQ_USER = os.getenv("RABBITMQ_DEFAULT_USER", "guest")
RABBITMQ_PASS = os.getenv("RABBITMQ_DEFAULT_PASS", "guest")
EXAM_EXCHANGE = os.getenv("EXAM_EXCHANGE", "exams.events")
QUEUE_NAME = "timetable.queue"


def connect_with_backoff():
    delay = 1
    while True:
        try:
            creds = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS)
            params = pika.ConnectionParameters(
                host=RABBITMQ_HOST,
                port=RABBITMQ_PORT,
                credentials=creds,
                heartbeat=30,
            )
            conn = pika.BlockingConnection(params)
            print(f"[timetable] Connected to RabbitMQ at {RABBITMQ_HOST}:{RABBITMQ_PORT}", flush=True)
            return conn
        except Exception as exc:
            print(f"[timetable] Waiting for RabbitMQ ({exc}), retry in {delay}s", flush=True)
            time.sleep(delay)
            delay = min(delay * 2, 16)


def on_message(ch, method, properties, body):
    event = json.loads(body.decode("utf-8"))
    print(
        f"[timetable] Updated timetable: exam={event.get('exam_id')} course={event.get('course')} slot={event.get('slot')}",
        flush=True,
    )
    ch.basic_ack(delivery_tag=method.delivery_tag)


def main():
    while True:
        conn = connect_with_backoff()
        try:
            ch = conn.channel()
            ch.exchange_declare(exchange=EXAM_EXCHANGE, exchange_type="topic", durable=True)
            ch.queue_declare(queue=QUEUE_NAME, durable=True)
            ch.queue_bind(exchange=EXAM_EXCHANGE, queue=QUEUE_NAME, routing_key="exam.#")
            ch.basic_qos(prefetch_count=1)
            ch.basic_consume(queue=QUEUE_NAME, on_message_callback=on_message)
            print("[timetable] Consuming events...", flush=True)
            ch.start_consuming()
        except Exception as exc:
            print(f"[timetable] Consumer error: {exc}, reconnecting...", flush=True)
            try:
                conn.close()
            except Exception:
                pass
            time.sleep(2)


if __name__ == "__main__":
    main()