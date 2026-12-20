"""Reception sees blood availability from BloodConnect."""

import unittest
from unittest.mock import patch

from app import create_app, db
from app.bloodconnect import BloodConnectError
from app.config import TestingConfig
from app.models import Receptionist, User

HOSPITALS = [
    {
        "id": "h1",
        "name": "City General Hospital",
        "address": "12 MG Road",
        "blood_bank_floor": "Second floor",
        "blood_bank_room": "Room 204",
        "stock": {"O+": 12, "O-": 0, "A+": 3},
    },
    {
        "id": "h2",
        "name": "Divine Touch Hospital",
        "address": "44 Residency Road",
        "blood_bank_floor": "First floor",
        "blood_bank_room": "Room 110",
        "stock": {"O+": 1, "O-": 6},
    },
]


class ReceptionBloodAvailabilityTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestingConfig)
        self.client = self.app.test_client()
        with self.app.app_context():
            user = User(username="reception_test", role="receptionist")
            user.set_password("Reception123!")
            db.session.add(user)
            db.session.flush()
            db.session.add(Receptionist(user_id=user.id, full_name="Reception Desk"))
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def login(self):
        self.client.post(
            "/login", data={"username": "reception_test", "password": "Reception123!"}
        )

    def test_shows_blood_availability_with_room_and_floor(self):
        self.login()
        with patch("app.bloodconnect.blood_availability", return_value=HOSPITALS):
            page = self.client.get("/receptionist/dashboard").get_data(as_text=True)
        self.assertIn("Blood Availability", page)
        self.assertIn("City General Hospital", page)
        self.assertIn("Room 204", page)
        self.assertIn("Second floor", page)
        self.assertIn("12 units available", page)
        self.assertIn("Low", page)
        self.assertIn("None", page)

    def test_can_pick_another_hospital(self):
        self.login()
        with patch("app.bloodconnect.blood_availability", return_value=HOSPITALS):
            page = self.client.get(
                "/receptionist/dashboard?blood_hospital=h2"
            ).get_data(as_text=True)
        self.assertIn("Room 110", page)
        self.assertIn("First floor", page)
        self.assertIn("1 unit available", page)

    def test_shows_message_when_bloodconnect_is_unreachable(self):
        self.login()
        with patch(
            "app.bloodconnect.blood_availability",
            side_effect=BloodConnectError("BloodConnect is not reachable right now."),
        ):
            page = self.client.get("/receptionist/dashboard").get_data(as_text=True)
        self.assertIn("Blood availability is not reachable right now.", page)


if __name__ == "__main__":
    unittest.main()
