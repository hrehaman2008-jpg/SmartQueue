"""Integration API tests: tokens for another app (e.g. BloodConnect)."""

import unittest

from app import create_app, db
from app.config import TestingConfig
from app.models import Patient, Receptionist, Token, User

API_KEY = "test-integration-key"


class IntegrationApiTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestingConfig)
        self.app.config["INTEGRATION_API_KEY"] = API_KEY
        self.client = self.app.test_client()
        self.headers = {"X-API-Key": API_KEY}

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def create(self, ref="visit-1", name="Asha Rao", phone="+91 90000 00001"):
        return self.client.post(
            "/api/integration/tokens",
            json={
                "external_ref": ref,
                "full_name": name,
                "phone": phone,
                "purpose": "Blood donation visit - City General Hospital",
            },
            headers=self.headers,
        )

    def test_api_needs_the_right_key(self):
        missing = self.client.post("/api/integration/tokens", json={})
        self.assertEqual(missing.status_code, 401)
        wrong = self.client.post(
            "/api/integration/tokens", json={}, headers={"X-API-Key": "wrong"}
        )
        self.assertEqual(wrong.status_code, 401)

    def test_empty_key_disables_the_api(self):
        self.app.config["INTEGRATION_API_KEY"] = ""
        response = self.create()
        self.assertEqual(response.status_code, 503)

    def test_create_is_idempotent_and_joins_the_general_queue(self):
        first = self.create()
        self.assertEqual(first.status_code, 201)
        token = first.get_json()["token"]
        self.assertEqual(token["status"], "active")
        self.assertEqual(token["queue_position"], 1)
        self.assertEqual(token["purpose"], "Blood donation visit - City General Hospital")
        self.assertTrue(token["token_number"].startswith("T-"))

        again = self.create()
        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.get_json()["token"]["token_number"], token["token_number"])
        with self.app.app_context():
            self.assertEqual(Token.query.filter_by(external_ref="visit-1").count(), 1)

    def test_same_phone_reuses_one_patient(self):
        self.assertEqual(self.create(ref="visit-1").status_code, 201)
        self.assertEqual(
            self.create(ref="visit-2", name="Asha R.").status_code, 201
        )
        with self.app.app_context():
            self.assertEqual(Patient.query.count(), 1)

    def test_create_needs_reference_and_name(self):
        self.assertEqual(
            self.client.post(
                "/api/integration/tokens",
                json={"full_name": "No Ref"},
                headers=self.headers,
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/api/integration/tokens",
                json={"external_ref": "visit-1", "full_name": "  "},
                headers=self.headers,
            ).status_code,
            400,
        )

    def test_status_update_closes_the_token_and_moves_the_queue(self):
        first = self.create(ref="visit-1").get_json()["token"]
        second = self.create(ref="visit-2", phone="+91 90000 00002").get_json()["token"]
        self.assertEqual(second["queue_position"], 2)

        bad = self.client.post(
            "/api/integration/tokens/visit-1/status",
            json={"status": "active"},
            headers=self.headers,
        )
        self.assertEqual(bad.status_code, 400)

        done = self.client.post(
            "/api/integration/tokens/visit-1/status",
            json={"status": "completed"},
            headers=self.headers,
        )
        self.assertEqual(done.status_code, 200)
        self.assertEqual(done.get_json()["token"]["status"], "completed")

        info = self.client.get(
            "/api/integration/tokens/visit-2", headers=self.headers
        ).get_json()["token"]
        self.assertEqual(info["queue_position"], 1)

        # A closed token stays closed.
        skipped = self.client.post(
            "/api/integration/tokens/visit-1/status",
            json={"status": "skipped"},
            headers=self.headers,
        ).get_json()["token"]
        self.assertEqual(skipped["status"], "completed")
        self.assertNotEqual(first["token_number"], "")

    def test_unknown_reference_returns_404(self):
        self.assertEqual(
            self.client.get("/api/integration/tokens/none", headers=self.headers).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                "/api/integration/tokens/none/status",
                json={"status": "completed"},
                headers=self.headers,
            ).status_code,
            404,
        )

    def test_walk_in_form_still_issues_a_token(self):
        with self.app.app_context():
            user = User(username="reception_test", role="receptionist")
            user.set_password("Reception123!")
            db.session.add(user)
            db.session.flush()
            db.session.add(Receptionist(user_id=user.id, full_name="Front Desk"))
            db.session.commit()

        login = self.client.post(
            "/login",
            data={"username": "reception_test", "password": "Reception123!"},
        )
        self.assertEqual(login.status_code, 302)

        response = self.client.post(
            "/receptionist/walkin",
            data={"full_name": "Walk In", "phone": "555-0142", "email": "", "reason": ""},
        )
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            token = Token.query.one()
            self.assertEqual(token.status, "active")
            self.assertEqual(token.patient.full_name, "Walk In")
            self.assertEqual(token.patient.phone, "555-0142")

        # Same phone number again reuses the patient.
        self.client.post(
            "/receptionist/walkin",
            data={"full_name": "Walk In", "phone": "5550142", "email": "", "reason": ""},
        )
        with self.app.app_context():
            self.assertEqual(Patient.query.count(), 1)
            self.assertEqual(Token.query.count(), 2)


if __name__ == "__main__":
    unittest.main()
