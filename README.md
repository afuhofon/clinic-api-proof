# Clinic API Proof

Proof-of-work demo by **Afuh Ofon** (Gentleman's Global).

> **Honest label:** This is a demonstration built with sample data.
> It is not past client work, holds no real patient data, and sends
> no real email or WhatsApp messages.

## What it proves

- Booking API endpoints (create, list, get, update status)
- Webhook endpoint (form / website pushes a `booking.created` event)
- Duplicate check (same email + date + service is rejected with `409`)
- JSON file storage (swap for a database in production)
- Reminder queue: tomorrow's Booked/Confirmed patients
- Feedback queue: yesterday's Completed patients
- Duplicate-safe processing: `reminder_sent` / `feedback_sent` flags,
  second run sends zero
- Event logs (`data/events.log`, one JSON line per event)
- Automated tests, Python standard library only, no dependencies

## Architecture

```text
Patient / website form
        |
        |  POST /webhooks/booking   (webhook = doorbell)
        v
+-------------------+      +--------------------+
|  Clinic API       |----->|  JSON storage      |
|  (app.py)         |      |  data/bookings.json|
+-------------------+      +--------------------+
        |
        |  GET /queue/reminders   (tomorrow, Booked/Confirmed)
        |  GET /queue/feedback    (yesterday, Completed)
        v
  Reminder / feedback process
  (demo: flags as sent; production: Make/n8n + email/WhatsApp,
   human approval, client-owned accounts and data)
```

API = waiter: you ask, system answers.
Webhook = doorbell: event happens, system is alerted instantly.

## Run

```bash
cd clinic-api-proof
python3 app.py            # http://127.0.0.1:8000
PORT=8080 python3 app.py  # custom port
```

## Test

```bash
python3 -m unittest discover -s tests -v
```

## Sample curl

```bash
# Health
curl http://127.0.0.1:8000/health

# Create booking (API)
curl -X POST http://127.0.0.1:8000/bookings \
  -H "Content-Type: application/json" \
  -d '{"patient_name":"Sample Patient","email":"sample@example.com",
       "appointment_date":"2026-12-26","service":"Dental checkup"}'

# Same request again -> 409 duplicate_booking

# Create booking via webhook
curl -X POST http://127.0.0.1:8000/webhooks/booking \
  -H "Content-Type: application/json" \
  -d '{"event":"booking.created","data":{"patient_name":"Sample Two",
       "email":"two@example.com","appointment_date":"2026-12-26",
       "service":"Cleaning"}}'

# List / queues / process
curl http://127.0.0.1:8000/bookings
curl http://127.0.0.1:8000/queue/reminders
curl -X POST http://127.0.0.1:8000/queue/reminders/process
curl http://127.0.0.1:8000/queue/feedback
curl -X POST http://127.0.0.1:8000/queue/feedback/process

# Update status
curl -X PATCH http://127.0.0.1:8000/bookings/<id> \
  -H "Content-Type: application/json" -d '{"status":"Completed"}'
```

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Status check |
| POST | `/bookings` | Create booking (duplicate-checked) |
| GET | `/bookings` | List bookings |
| GET | `/bookings/<id>` | One booking |
| PATCH | `/bookings/<id>` | Change status |
| POST | `/webhooks/booking` | Receive `booking.created` event |
| GET | `/queue/reminders` | Tomorrow's reminder queue |
| POST | `/queue/reminders/process` | Flag reminders sent (demo) |
| GET | `/queue/feedback` | Yesterday's feedback queue |
| POST | `/queue/feedback/process` | Flag feedback sent (demo) |

Statuses: `Booked`, `Confirmed`, `Completed`, `Cancelled`, `No-show`.

## Limitations (production would add)

- Authentication / API keys and role-based access
- Real database instead of JSON file, backups, audit trail
- Real email/WhatsApp sending via client-owned accounts, consent,
  approved templates, human approval for sensitive messages
- Webhook signature verification, retries, rate limiting
- Privacy/security review before any real patient data

## Related proof

- Website: https://gentlemans-global.pages.dev
- Live Business System Demo: https://gentlemans-global.pages.dev/demo
- GitHub: https://github.com/afuhofon
