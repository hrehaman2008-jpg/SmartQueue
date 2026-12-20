"""Blood donation option inside SmartQueue (uses the BloodConnect API)."""

import unittest
from unittest.mock import patch

from app import create_app, db
from app.bloodconnect import BloodConnectError
from app.config import TestingConfig
from app.models import Patient, User


class BloodDonationTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestingConfig)
        self.client = self.app.test_client()
        with self.app.app_context():
            user = User(username="donor_patient", role="patient")
            user.set_password("Patient123!")
            db.session.add(user)
            db.session.flush()
            db.session.add(
                Patient(
                    user_id=user.id,
                    full_name="Asha Rao",
                    phone="9876543210",
                    date_of_birth=None,
                )
            )
            db.session.commit()
            self.user_id = user.id
        self.client.post(
            "/login", data={"username": "donor_patient", "password": "Patient123!"}
        )

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def donor(self):
        return {
            "full_name": "Asha Rao",
            "blood_group": "O+",
            "location_label": "Indiranagar, Bengaluru",
            "consent_status": "GRANTED",
        }

    def test_unregistered_patient_sees_the_form(self):
        with patch(
            "app.bloodconnect.get_donor",
            side_effect=BloodConnectError("Donor is not registered.", 404, "not_registered"),
        ):
            page = self.client.get("/patient/blood-donation").get_data(as_text=True)
        self.assertIn("Register as a blood donor", page)
        self.assertIn("Blood Donation", page)

    def test_registration_sends_the_donor_details(self):
        with patch(
            "app.bloodconnect.get_donor",
            side_effect=BloodConnectError("Donor is not registered.", 404, "not_registered"),
        ), patch("app.bloodconnect.register_donor") as register:
            response = self.client.post(
                "/patient/blood-donation",
                data={
                    "full_name": "Asha Rao",
                    "phone": "9876543210",
                    "blood_group": "O+",
                    "date_of_birth": "1995-05-05",
                    "location_label": "Indiranagar, Bengaluru",
                    "latitude": "12.97",
                    "longitude": "77.59",
                    "consent": "y",
                },
            )
        self.assertEqual(response.status_code, 302)
        register.assert_called_once()
        ref, payload = register.call_args.args
        self.assertEqual(ref, self.user_id)
        self.assertEqual(payload["blood_group"], "O+")
        self.assertEqual(payload["date_of_birth"], "1995-05-05")
        self.assertEqual(payload["latitude"], 12.97)
        self.assertTrue(payload["consent"])

    def test_bloodconnect_error_is_shown(self):
        with patch(
            "app.bloodconnect.get_donor",
            side_effect=BloodConnectError("Donor is not registered.", 404, "not_registered"),
        ), patch(
            "app.bloodconnect.register_donor",
            side_effect=BloodConnectError("Enter a valid 10-digit Indian mobile number.", 400),
        ):
            response = self.client.post(
                "/patient/blood-donation",
                data={
                    "full_name": "Asha Rao",
                    "phone": "1234567890",
                    "blood_group": "O+",
                    "date_of_birth": "1995-05-05",
                    "location_label": "Indiranagar, Bengaluru",
                    "latitude": "12.97",
                    "longitude": "77.59",
                    "consent": "y",
                },
            )
        self.assertEqual(response.status_code, 200)
        self.assertIn("Enter a valid 10-digit Indian mobile number.", response.get_data(as_text=True))

    def test_registered_donor_lists_hospitals_and_visits(self):
        hospitals = [
            {
                "id": "11111111-1111-1111-1111-111111111111",
                "name": "City General Hospital",
                "address": "12 MG Road",
                "blood_bank_floor": "Second floor",
                "blood_bank_room": "Room 204",
                "distance_km": 1.1,
                "open_visit": None,
            }
        ]
        visits = [
            {
                "id": "22222222-2222-2222-2222-222222222222",
                "status": "SCHEDULED",
                "scheduled_at": "2026-12-18T05:00:00+00:00",
                "place": "Blood bank",
                "queue_token": "T-5166",
                "hospital": {
                    "name": "City General Hospital",
                    "blood_bank_floor": "Second floor",
                    "blood_bank_room": "Room 204",
                },
            }
        ]
        with patch("app.bloodconnect.get_donor", return_value={"donor": self.donor()}), patch(
            "app.bloodconnect.hospitals", return_value=hospitals
        ), patch("app.bloodconnect.visits", return_value=visits):
            page = self.client.get("/patient/blood-donation").get_data(as_text=True)
        self.assertIn("Registered", page)
        self.assertIn("Queue token T-5166", page)
        self.assertIn("Ask to donate", page)
        self.assertIn("Room 204", page)
        self.assertIn("Second floor", page)

    def test_ask_and_cancel_visit(self):
        with patch("app.bloodconnect.request_visit") as request_visit:
            response = self.client.post(
                "/patient/blood-donation/visits",
                data={"hospital_id": "11111111-1111-1111-1111-111111111111"},
            )
        self.assertEqual(response.status_code, 302)
        request_visit.assert_called_once_with(
            self.user_id, "11111111-1111-1111-1111-111111111111"
        )

        with patch("app.bloodconnect.cancel_visit") as cancel_visit:
            response = self.client.post(
                "/patient/blood-donation/visits/22222222-2222-2222-2222-222222222222/cancel"
            )
        self.assertEqual(response.status_code, 302)
        cancel_visit.assert_called_once_with(
            self.user_id, "22222222-2222-2222-2222-222222222222"
        )

    def test_option_is_off_without_a_bloodconnect_url(self):
        self.app.config["BLOODCONNECT_URL"] = ""
        with patch("app.bloodconnect.get_donor") as get_donor:
            page = self.client.get("/patient/blood-donation").get_data(as_text=True)
        self.assertIn("not available right now", page)
        get_donor.assert_not_called()

    def test_menu_link_hides_when_option_is_off(self):
        on = self.client.get("/patient/dashboard").get_data(as_text=True)
        self.assertIn("/patient/blood-donation", on)
        self.app.config["BLOODCONNECT_URL"] = ""
        off = self.client.get("/patient/dashboard").get_data(as_text=True)
        self.assertNotIn("/patient/blood-donation", off)


if __name__ == "__main__":
    unittest.main()
