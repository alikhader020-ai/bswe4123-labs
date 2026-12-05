import argparse
import hashlib
import json
import os
import sys
import time
import uuid
from datetime import datetime
import httpx

COURSES_URL = os.getenv("UNI_COURSES_URL", "http://localhost:8001")
ENROLL_URL = os.getenv("UNI_ENROLL_URL", "http://localhost:8002")
TIMEOUT = float(os.getenv("UNI_TIMEOUT", "2.0"))
RETRIES = int(os.getenv("UNI_RETRIES", "3"))
LOG_FILE = os.getenv("UNI_LOG_FILE", "client.log")


def log(level: str, message: str, rid: str, **fields):
    entry = {
        "time": datetime.now().isoformat(timespec="milliseconds"),
        "level": level,
        "service": "client",
        "request_id": rid,
        "message": message,
        **fields,
    }
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def call(
    method: str,
    url: str,
    body: dict | None = None,
    key: str | None = None,
    force_retry: bool = False,
) -> tuple[httpx.Response | None, str]:
    rid = uuid.uuid4().hex[:12]
    headers = {"X-Request-ID": rid}
    if key:
        headers["Idempotency-Key"] = key

    safe = method in ("GET", "PUT", "DELETE") or key is not None or force_retry
    attempts = RETRIES if safe else 1
    path = url.split("//", 1)[1].split("/", 1)[1]
    start = time.perf_counter()

    for attempt in range(1, attempts + 1):
        try:
            reply = httpx.request(method, url, json=body, headers=headers, timeout=TIMEOUT)
            if reply.status_code < 500:
                log(
                    "INFO",
                    "request",
                    rid,
                    method=method,
                    path="/" + path,
                    status=reply.status_code,
                    attempts=attempt,
                    replayed=reply.headers.get("Idempotent-Replayed"),
                    duration_ms=round((time.perf_counter() - start) * 1000, 1),
                )
                return reply, rid
            reason = f"status {reply.status_code}"
        except httpx.TimeoutException:
            reason = "timeout"
        except httpx.ConnectError:
            reason = "cannot connect"

        log("WARNING", "attempt failed", rid, attempt=attempt, reason=reason)
        if attempt < attempts:
            time.sleep(0.5 * 2 ** (attempt - 1))

    log(
        "ERROR",
        "operation failed",
        rid,
        method=method,
        path="/" + path,
        attempts=attempts,
        duration_ms=round((time.perf_counter() - start) * 1000, 1),
    )
    return None, rid


def show(reply: httpx.Response | None, rid: str, ok_text: str) -> bool:
    if reply is None:
        print(f"? no answer: the outcome is UNKNOWN. Check before trying again. [request {rid}]")
        return False
    if reply.status_code < 300:
        again = " (answer replayed: it was already done)" if reply.headers.get("Idempotent-Replayed") else ""
        print(f"OK {reply.status_code} {ok_text}{again} [request {rid}]")
        return True
    data = reply.json()
    error = data.get("error", {})
    if isinstance(error, dict):
        print(f"X {reply.status_code} {error.get('message', reply.text)} [request {rid}]")
        for d in error.get("details", []):
            if isinstance(d, dict) and "field" in d and "problem" in d:
                print(f"  {d['field']}: {d['problem']}")
            else:
                print(f"  {d}")
    else:
        detail = data.get("detail", reply.text)
        print(f"X {reply.status_code} {detail} [request {rid}]")
    return False


def cmd_courses(args):
    reply, rid = call("GET", f"{COURSES_URL}/courses")
    if show(reply, rid, "courses:"):
        for c in reply.json():
            print(f"  {c['code']} {c['title']:<40} credits {c['credits']} capacity {c['capacity']}")


def cmd_add_course(args):
    body = {
        "code": args.code,
        "title": args.title,
        "credits": args.credits,
        "capacity": args.capacity,
    }
    reply, rid = call("PUT", f"{COURSES_URL}/courses/{args.code}", body)
    return show(reply, rid, f"course {args.code} saved")


def cmd_enroll(args):
    key = None if args.no_key else (args.key or uuid.uuid4().hex)
    body = {"student_id": args.student, "course_code": args.code}
    reply, rid = call(
        "POST",
        f"{ENROLL_URL}/enrollments",
        body,
        key=key,
        force_retry=args.force_retry,
    )
    return show(reply, rid, f"{args.student} enrolled in {args.code}")


def cmd_schedule(args):
    reply, rid = call("GET", f"{ENROLL_URL}/students/{args.student}/schedule")
    if show(reply, rid, f"schedule of {args.student}:"):
        for c in reply.json()["courses"]:
            print(f"  {c['code']} {c['title']}")


def cmd_enroll_batch(args):
    with open(args.file, encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip() and not line.startswith("#")]

    results = {"ok": 0, "replayed": 0, "rejected": 0, "unknown": 0}
    start = time.perf_counter()

    for n, line in enumerate(lines, 1):
        student, code = [part.strip() for part in line.split(",")]
        key = None if args.no_key else hashlib.sha256(f"{args.file}:{line}".encode()).hexdigest()[:32]
        reply, _ = call("POST", f"{ENROLL_URL}/enrollments", {"student_id": student, "course_code": code}, key=key)
        if reply is None:
            results["unknown"] += 1
        elif reply.headers.get("Idempotent-Replayed"):
            results["replayed"] += 1
        elif reply.status_code < 300:
            results["ok"] += 1
        else:
            results["rejected"] += 1
        status = reply.status_code if reply is not None else "???"
        print(f"[{n:>3}/{len(lines)}] {student} {code} -> {status}", flush=True)

    print(f"\n{results} in {time.perf_counter() - start:.1f} s")


parser = argparse.ArgumentParser(prog="uni", description="Client for the university services")
sub = parser.add_subparsers(required=True)

p = sub.add_parser("courses", help="list all courses")
p.set_defaults(func=cmd_courses)

p = sub.add_parser("add-course", help="create or replace a course")
p.add_argument("code")
p.add_argument("title")
p.add_argument("credits", type=int)
p.add_argument("capacity", type=int)
p.set_defaults(func=cmd_add_course)

p = sub.add_parser("enroll", help="enroll a student in a course")
p.add_argument("student")
p.add_argument("code")
p.add_argument("--no-key", action="store_true", help="send no Idempotency-Key")
p.add_argument("--key", help="use this Idempotency-Key instead of a new one")
p.add_argument("--force-retry", action="store_true", help="retry even without a key (unsafe!)")
p.set_defaults(func=cmd_enroll)

p = sub.add_parser("schedule", help="show the courses of a student")
p.add_argument("student")
p.set_defaults(func=cmd_schedule)

p = sub.add_parser("enroll-batch", help="enroll every 'student, course' line of a CSV file")
p.add_argument("file")
p.add_argument("--no-key", action="store_true")
p.set_defaults(func=cmd_enroll_batch)

if __name__ == "__main__":
    args = parser.parse_args()
    ok = args.func(args)
    sys.exit(0 if ok in (None, True) else 1)
