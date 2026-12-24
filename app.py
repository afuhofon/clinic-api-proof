#!/usr/bin/env python3
"""Clinic API proof-of-work demo.

Honest demo only: sample data, local JSON storage, no real patients,
no real messages sent. Python standard library only.
"""
import json
import os
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

BASE = Path(__file__).resolve().parent
DATA_FILE = Path(os.environ.get("CLINIC_DATA_FILE", BASE / "data" / "bookings.json"))
LOG_FILE = Path(os.environ.get("CLINIC_LOG_FILE", BASE / "data" / "events.log"))
VALID_STATUSES = {"Booked", "Confirmed", "Completed", "Cancelled", "No-show"}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def log_event(event, detail):
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps({"at": now_iso(), "event": event, "detail": detail})
    with LOG_FILE.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def load_bookings():
    if not DATA_FILE.exists():
        return []
    try:
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []


def save_bookings(bookings):
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = DATA_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(bookings, indent=2), encoding="utf-8")
    tmp.replace(DATA_FILE)


def validate_booking(payload):
    errors = []
    for field in ("patient_name", "email", "appointment_date", "service"):
        if not str(payload.get(field, "")).strip():
            errors.append(f"{field} is required")
    email = str(payload.get("email", "")).strip().lower()
    if email and not EMAIL_RE.match(email):
        errors.append("email is invalid")
    appt = str(payload.get("appointment_date", "")).strip()
    if appt:
        try:
            date.fromisoformat(appt)
        except ValueError:
            errors.append("appointment_date must be YYYY-MM-DD")
    status = payload.get("status", "Booked")
    if status not in VALID_STATUSES:
        errors.append(f"status must be one of {sorted(VALID_STATUSES)}")
    return errors


def find_duplicate(bookings, payload):
    email = str(payload.get("email", "")).strip().lower()
    appt = str(payload.get("appointment_date", "")).strip()
    service = str(payload.get("service", "")).strip().lower()
    for b in bookings:
        if (
            b.get("email", "").lower() == email
            and b.get("appointment_date") == appt
            and b.get("service", "").lower() == service
            and b.get("status") not in {"Cancelled"}
        ):
            return b
    return None


def create_booking(payload, source="api"):
    errors = validate_booking(payload)
    if errors:
        return 400, {"error": "validation_failed", "details": errors}
    bookings = load_bookings()
    duplicate = find_duplicate(bookings, payload)
    if duplicate:
        log_event("duplicate_rejected", {"booking_id": duplicate["id"], "source": source})
        return 409, {"error": "duplicate_booking", "existing_booking_id": duplicate["id"]}
    booking = {
        "id": str(uuid.uuid4()),
        "patient_name": str(payload["patient_name"]).strip(),
        "email": str(payload["email"]).strip().lower(),
        "phone": str(payload.get("phone", "")).strip(),
        "appointment_date": str(payload["appointment_date"]).strip(),
        "service": str(payload["service"]).strip(),
        "status": payload.get("status", "Booked"),
        "source": source,
        "reminder_sent": False,
        "feedback_sent": False,
        "created_at": now_iso(),
    }
    bookings.append(booking)
    save_bookings(bookings)
    log_event("booking_created", {"booking_id": booking["id"], "source": source})
    return 201, booking


def reminder_queue(bookings, today=None):
    today = today or date.today()
    tomorrow = (today + timedelta(days=1)).isoformat()
    return [
        b for b in bookings
        if b.get("appointment_date") == tomorrow
        and b.get("status") in {"Booked", "Confirmed"}
        and not b.get("reminder_sent")
    ]


def feedback_queue(bookings, today=None):
    today = today or date.today()
    yesterday = (today - timedelta(days=1)).isoformat()
    return [
        b for b in bookings
        if b.get("appointment_date") == yesterday
        and b.get("status") == "Completed"
        and not b.get("feedback_sent")
    ]


def process_queue(kind, today=None):
    """Mark queued items as sent (demo: no real email/WhatsApp is sent)."""
    bookings = load_bookings()
    queue = reminder_queue(bookings, today) if kind == "reminders" else feedback_queue(bookings, today)
    flag = "reminder_sent" if kind == "reminders" else "feedback_sent"
    ids = {b["id"] for b in queue}
    for b in bookings:
        if b["id"] in ids:
            b[flag] = True
    if ids:
        save_bookings(bookings)
    log_event(f"{kind}_processed", {"count": len(ids), "booking_ids": sorted(ids)})
    return {"kind": kind, "sent_count": len(ids), "booking_ids": sorted(ids),
            "note": "Demo only: flagged as sent, no real message delivered."}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # quieter console
        log_event("http", {"path": self.path, "method": self.command})

    def send_json(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self):
        path = urlparse(self.path).path
        bookings = load_bookings()
        if path in ("/", "/health"):
            return self.send_json(200, {"status": "ok", "service": "clinic-api-proof",
                                         "demo": True, "bookings": len(bookings)})
        if path == "/bookings":
            return self.send_json(200, {"bookings": bookings})
        if path.startswith("/bookings/"):
            bid = path.split("/", 2)[2]
            match = next((b for b in bookings if b["id"] == bid), None)
            return self.send_json(200 if match else 404, match or {"error": "not_found"})
        if path == "/queue/reminders":
            return self.send_json(200, {"queue": reminder_queue(bookings)})
        if path == "/queue/feedback":
            return self.send_json(200, {"queue": feedback_queue(bookings)})
        return self.send_json(404, {"error": "not_found", "path": path})

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            payload = self.read_json()
        except (json.JSONDecodeError, UnicodeDecodeError):
            return self.send_json(400, {"error": "invalid_json"})
        if path == "/bookings":
            status, body = create_booking(payload, source="api")
            return self.send_json(status, body)
        if path == "/webhooks/booking":
            # Webhook = doorbell: form/payment/website pushes event to us.
            event = payload.get("event", "booking.created")
            data = payload.get("data", payload)
            log_event("webhook_received", {"event": event})
            if event != "booking.created":
                return self.send_json(202, {"accepted": True, "event": event, "action": "ignored"})
            status, body = create_booking(data, source="webhook")
            return self.send_json(status, body)
        if path == "/queue/reminders/process":
            return self.send_json(200, process_queue("reminders"))
        if path == "/queue/feedback/process":
            return self.send_json(200, process_queue("feedback"))
        return self.send_json(404, {"error": "not_found", "path": path})

    def do_PATCH(self):
        path = urlparse(self.path).path
        if not path.startswith("/bookings/"):
            return self.send_json(404, {"error": "not_found"})
        try:
            payload = self.read_json()
        except (json.JSONDecodeError, UnicodeDecodeError):
            return self.send_json(400, {"error": "invalid_json"})
        status = payload.get("status")
        if status not in VALID_STATUSES:
            return self.send_json(400, {"error": "invalid_status",
                                         "valid": sorted(VALID_STATUSES)})
        bookings = load_bookings()
        bid = path.split("/", 2)[2]
        for b in bookings:
            if b["id"] == bid:
                b["status"] = status
                save_bookings(bookings)
                log_event("booking_status_changed", {"booking_id": bid, "status": status})
                return self.send_json(200, b)
        return self.send_json(404, {"error": "not_found"})


def main():
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Clinic API proof (demo) running at http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
