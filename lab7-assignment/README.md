# Lab Assignment 7: The Exam System in One Command

- Student: Ali Khader
- ID: 120220101
- Folder: bswe4123-labs/lab7-assignment

## One Command to Start
cp .env.example .env
docker compose up --build -d

## Service Health & docker compose ps
NAME                        SERVICE        STATUS          PORTS
lab7-assignment-rabbitmq-1  rabbitmq       Up (healthy)    0.0.0.0:15672->15672/tcp
lab7-assignment-room_booking-1 room_booking Up (healthy)
lab7-assignment-scheduler-1 scheduler      Up (healthy)    0.0.0.0:8000->8000/tcp
lab7-assignment-notifier-1  notifier       Up
lab7-assignment-timetable-1 timetable      Up

## Step 1: Dockerfile & Image Metrics
- Libraries are installed in a separate layer before copying source code so edits to *.py reuse the dependency cache.
- .dockerignore excludes caches, .env, logs, and Git metadata.
- Containers run as non-root user appuser (UID 10001).
- Image size: <record actual image size from docker images>
- Rebuild time after changing one .py file: <record actual elapsed time>

## Step 3: Health Checks & Room Booking Outage
- /health/live confirms the process is running; /health/ready checks downstream readiness (room_booking and RabbitMQ for scheduler).
- Consumers (notifier_consumer.py, timetable_consumer.py) wait for RabbitMQ with exponential backoff (1s -> 2s -> 4s -> 8s -> 16s).
- Stopping room_booking: scheduler's /health/ready returns 503 (Not ready), and POST /exams returns 503 (Room service unavailable) without publishing a phantom event.
- Recovery: Once room_booking restarts and passes service_healthy, scheduler returns to healthy and POST /exams succeeds again.
- Sample log lines:
  - [notifier] Connected to RabbitMQ at rabbitmq:5672
  - GET /health/ready -> 503 Service Unavailable

## Step 4: Scaling notifier vs room_booking
- Scaling notifier to 3 copies (docker compose up -d --scale notifier=3) shares 30 exams across the 3 consumers competing on notifier.queue with prefetch_count=1.
- room_booking as 3 copies today: Not safe as-is because BOOKINGS is an in-memory Python dictionary per container, so 3 replicas would not share booking state and could double-book the same room and slot.
- Changes needed: Move booking state and uniqueness constraints (room_id + slot) into a shared database (e.g., PostgreSQL) or distributed lock/transactions, then run behind a load balancer.