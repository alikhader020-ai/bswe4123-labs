# Lab 5: Building a Client for a Distributed Service

- **Student Name:** Ali Khader (علي رمضان خضر)
- **Course:** BSWE 4123 - Distributed Software Systems Laboratory

## Read the Code — Questions & Answers

1. **Why does the service compare a fingerprint of the body, and not only the key?**
   To make sure the client is repeating the exact same request payload under that `Idempotency-Key`. If the same key is reused with a different body, returning a `422` error prevents accidental or mismatched request replay.

2. **Only successful results are saved under a key. What would go wrong if a 503 were saved?**
   If a `503` (service unavailable) error were cached under the key, later retries would keep getting a `503` error even after the downstream service recovers, blocking valid enrollments.

3. **In `lose_first_reply`, the enrollment is saved before the delay. Why does that make it a lost reply and not a lost request?**
   Because the request reached the service and completed its state change before the `3s` delay/timeout occurred on the client side; only the response back to the client was delayed/lost.

4. **Which operations does `call` retry? Why is a `POST` without a key never retried, unless you force it?**
   `call` retries safe/idempotent methods (`GET`, `PUT`, `DELETE`) and requests that carry an `Idempotency-Key` (or when `--force-retry` is set). A `POST` without a key is not retried by default because repeating a non-idempotent request could create duplicate side effects (such as duplicate enrollments).

5. **Why does the client keep the same `X-Request-ID` and the same `Idempotency-Key` on every attempt?**
   Keeping the same `X-Request-ID` allows tracing all retry attempts of one logical operation across logs, while keeping the same `Idempotency-Key` lets the server recognize retries of the same operation and return the saved result instead of repeating the work.

6. **When no answer arrives, the client prints `"the outcome is UNKNOWN"`. Why not `"failed"`?**
   Because a timeout or connection drop after sending means we do not know whether the server processed the request before the response was lost; calling it `"failed"` would be misleading if the change actually took effect.

## Experiments Summary

### Experiment 1: End-to-End Client & Request Tracing
- Valid commands (`add-course`, `courses`, `enroll`, `schedule`) return `200`/`201` with clear status lines, while invalid inputs or duplicate enrollments return `4xx` errors (`422` / `409`).
- Following a single `request_id` across `client.log`, `enrollment.log`, and `courses.log` links the client call, enrollment handling, and course lookup into one trace.
- A second `enroll` for the same student and course with a new key is still rejected (`409`) because the enrollment state already exists on the server.

### Experiment 2: Lost Reply (`LOSE_FIRST_REPLY=1`)
- **No key, no retry (`--no-key`):** Client reports unknown outcome on timeout, while the enrollment was saved on the first attempt.
- **No key, forced retry (`--no-key --force-retry`):** Client retries without a key and reports an error (`409` on the second attempt since the student is already enrolled). An unsafe forced retry on a non-idempotent action (like charging a payment or creating a duplicate record) can cause duplicate effects.
- **With default key:** Retries with the same `Idempotency-Key`, gets the replayed response (`Idempotent-Replayed: true`), and keeps the state consistent.

### Experiment 3 & 4: Latency & Safe Batch Retries
- Total time seen by the client includes network overhead, retries, and backoff delays in addition to service processing time (`COURSES_DELAY`). Student experience depends on end-to-end client latency, while measuring at the client captures what users actually experience.
- `enroll-batch` derives deterministic keys from the file line so re-running after an interruption replays already-completed items instead of duplicating work, whereas `uuid4()` would generate new keys on every run and lose idempotency across runs.
