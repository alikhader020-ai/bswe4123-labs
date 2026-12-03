import json
import math
import time
from datetime import date, timedelta
import httpx

SCHEDULER_URL = "http://127.0.0.1:8000"
SCHEDULER_LOG = "exam_scheduler.log"
ROOM_LOG = "room_booking.log"
TOTAL_REQUESTS = 50


def percentile(sorted_values: list[float], p: float) -> float:
    if not sorted_values:
        return 0.0
    idx = math.ceil((p / 100.0) * len(sorted_values)) - 1
    idx = max(0, min(idx, len(sorted_values) - 1))
    return round(sorted_values[idx], 2)


def main() -> None:
    exam_day = (date.today() + timedelta(days=7)).isoformat()
    durations_ms: list[float] = []
    sent_request_ids: list[str] = []

    print(f"Sending {TOTAL_REQUESTS} exam scheduling requests to {SCHEDULER_URL}/exams ...")

    with httpx.Client(timeout=10.0) as client:
        for i in range(1, TOTAL_REQUESTS + 1):
            payload = {
                "exam_id": f"EX-BSWE4123-{i:03d}",
                "course_code": "BSWE4123",
                "day": exam_day,
                "start_hour": 9,
                "end_hour": 11,
                "students": 40,
            }
            t0 = time.perf_counter()
            resp = client.post(f"{SCHEDULER_URL}/exams", json=payload)
            elapsed = round((time.perf_counter() - t0) * 1000, 2)
            durations_ms.append(elapsed)

            body = resp.json()
            req_id = body.get("request_id")
            if req_id:
                sent_request_ids.append(req_id)

    # Read logs and compute metrics
    scheduler_records = []
    with open(SCHEDULER_LOG, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rec = json.loads(line)
                if rec.get("request_id") in sent_request_ids:
                    scheduler_records.append(rec)

    room_records = []
    with open(ROOM_LOG, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rec = json.loads(line)
                if rec.get("request_id") in sent_request_ids:
                    room_records.append(rec)

    succeeded_after_retry = [
        rec
        for rec in scheduler_records
        if rec.get("event") == "exam_scheduled" and rec.get("attempt", 1) > 1
    ]

    sorted_durations = sorted(durations_ms)
    p50 = percentile(sorted_durations, 50)
    p95 = percentile(sorted_durations, 95)

    print("\n=== Experiment Summary (50 Requests) ===")
    print(f"Total requests sent: {TOTAL_REQUESTS}")
    print(f"Succeeded only after a retry: {len(succeeded_after_retry)}")
    print(f"POST /exams p50 latency: {p50} ms")
    print(f"POST /exams p95 latency: {p95} ms")

    if succeeded_after_retry:
        sample_id = succeeded_after_retry[0]["request_id"]
        print(f"\n=== Full Trail Across Both Services for Request ID: {sample_id} ===")
        combined = [
            r for r in (scheduler_records + room_records) if r.get("request_id") == sample_id
        ]
        combined.sort(key=lambda r: r.get("timestamp", ""))
        for entry in combined:
            print(json.dumps(entry, ensure_ascii=False))
    else:
        print("\nNo request succeeded after a retry in this run; run again if needed.")


if __name__ == "__main__":
    main()
