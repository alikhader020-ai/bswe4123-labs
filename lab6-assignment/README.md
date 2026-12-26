# Lab Assignment 6

Student: Ali Khader (120220101)

## Run Commands
- Start scheduler: `uvicorn scheduler_service:app --reload --port 8000`
- Start timetable consumer: `python timetable_consumer.py`
- Start notifier 1: `WORKER_ID=notifier-1 FAIL_RATE=0.30 python notifier_consumer.py`
- Start notifier 2: `WORKER_ID=notifier-2 FAIL_RATE=0.30 python notifier_consumer.py`

## Step 4 Results
- Total exams scheduled: >= 30
- Emails sent per worker: <fill after run>
- Retries count: <fill after run>
- Dead-letter queue contents: <fill after run>
- Timetable uniqueness check: <fill after run>

## Sample Retry Log
<paste log lines of one retried event>