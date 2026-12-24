import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
_tmp = tempfile.mkdtemp()
os.environ["CLINIC_DATA_FILE"] = str(Path(_tmp) / "bookings.json")
os.environ["CLINIC_LOG_FILE"] = str(Path(_tmp) / "events.log")
import app  # noqa: E402


def payload(**over):
    base = {
        "patient_name": "Sample Patient",
        "email": "sample@example.com",
        "phone": "+237600000000",
        "appointment_date": (date.today() + timedelta(days=1)).isoformat(),
        "service": "Dental checkup",
    }
    base.update(over)
    return base


class ClinicApiTest(unittest.TestCase):
    def setUp(self):
        app.save_bookings([])

    def test_create_booking(self):
        status, body = app.create_booking(payload())
        self.assertEqual(status, 201)
        self.assertEqual(body["status"], "Booked")
        self.assertFalse(body["reminder_sent"])

    def test_validation(self):
        status, body = app.create_booking(payload(email="bad"))
        self.assertEqual(status, 400)
        self.assertIn("email is invalid", body["details"])

    def test_duplicate_rejected(self):
        app.create_booking(payload())
        status, body = app.create_booking(payload())
        self.assertEqual(status, 409)
        self.assertEqual(body["error"], "duplicate_booking")

    def test_cancelled_allows_rebook(self):
        _, first = app.create_booking(payload())
        bookings = app.load_bookings()
        bookings[0]["status"] = "Cancelled"
        app.save_bookings(bookings)
        status, _ = app.create_booking(payload())
        self.assertEqual(status, 201)

    def test_reminder_queue_tomorrow_only(self):
        app.create_booking(payload())
        app.create_booking(payload(email="later@example.com",
                                   appointment_date=(date.today() + timedelta(days=5)).isoformat()))
        queue = app.reminder_queue(app.load_bookings())
        self.assertEqual(len(queue), 1)
        result = app.process_queue("reminders")
        self.assertEqual(result["sent_count"], 1)
        # second run sends zero duplicates
        self.assertEqual(app.process_queue("reminders")["sent_count"], 0)

    def test_feedback_queue_completed_yesterday(self):
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        app.create_booking(payload(appointment_date=yesterday, status="Completed"))
        app.create_booking(payload(email="noshow@example.com",
                                   appointment_date=yesterday, status="No-show"))
        queue = app.feedback_queue(app.load_bookings())
        self.assertEqual(len(queue), 1)
        self.assertEqual(app.process_queue("feedback")["sent_count"], 1)
        self.assertEqual(app.process_queue("feedback")["sent_count"], 0)


if __name__ == "__main__":
    unittest.main()
