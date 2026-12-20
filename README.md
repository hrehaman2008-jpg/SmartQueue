# SmartQueue

SmartQueue is a clinic queue and digital token app built with Flask. It has
three roles: patient, receptionist and doctor hand out, call and close tokens.

This copy is set up to run next to **BloodConnect** on the same machine.

## Run it

```bash
cd SmartQueue
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt   # Windows
# source .venv/bin/activate && pip install -r requirements.txt  # macOS / Linux
ENABLE_DEMO_SEEDING=1 .venv/Scripts/python.exe run.py
```

Open **http://127.0.0.1:5001**.

* The default port is **5001**. BloodConnect uses port 5000, so the two apps can
  run at the same time. Set `PORT` to change it.
* The database is SQLite at `instance/queue.db` by default. Set `DATABASE_URL`
  (PostgreSQL) to use another database. The tables are created on first start.
* `ENABLE_DEMO_SEEDING=1` creates the demo accounts if they are missing.

### Demo accounts

| Role | Username | Password |
| --- | --- | --- |
| Patient | `patient_demo` | `Patient123!` |
| Doctor | `doctor_demo` | `Doctor123!` |
| Receptionist | `reception_demo` | `Reception123!` |

The passwords come from the `DEMO_*_PASSWORD` environment variables (or the
documented development defaults above). Production refuses the defaults.

## Settings

| Variable | Default | Meaning |
| --- | --- | --- |
| `PORT` | `5001` | Port for `run.py` |
| `FLASK_SECRET_KEY` | dev fallback | Session signing key. Must be set in production |
| `DATABASE_URL` | SQLite file | Database connection string |
| `CLINIC_TIMEZONE` | `UTC` | Time zone of the booking form |
| `ENABLE_DEMO_SEEDING` | off | Set to `1` to create demo accounts |
| `INTEGRATION_API_KEY` | `dev-smartqueue-key` (dev only) | Key for the integration API. Empty disables the API. Production has no default |

## Integration API (for BloodConnect)

Other apps can put a person into the general queue and read or close that
token. Every request needs the header `X-API-Key: <INTEGRATION_API_KEY>`.
The API never returns patient phone or email.

| Method | Path | Body | Result |
| --- | --- | --- | --- |
| `POST` | `/api/integration/tokens` | `external_ref`, `full_name`, optional `phone`, `purpose`, `email` | `201` with a new token, or `200` with the same token if `external_ref` was seen before |
| `GET` | `/api/integration/tokens/<external_ref>` | - | `200` with the token, or `404` |
| `POST` | `/api/integration/tokens/<external_ref>/status` | `{"status": "completed"}` or `{"status": "skipped"}` | `200` with the updated token |

The reply looks like this:

```json
{"token": {"token_number": "T-0472", "status": "active", "queue_position": 1, "purpose": "Blood donation visit - City General Hospital", "external_ref": "..."}}
```

* A token starts as `active` in the general queue (no doctor). A doctor or the
  receptionist sees it on the normal queue board and can call, complete or
  skip it.
* `completed` means the visit happened. `skipped` is used when the visit was
  cancelled. A token that is already closed stays closed.
* Errors: `401` bad or missing key, `400` bad body, `404` unknown
  `external_ref`, `503` no key configured on the server.

Example:

```bash
curl -X POST http://127.0.0.1:5001/api/integration/tokens \
  -H "Content-Type: application/json" -H "X-API-Key: dev-smartqueue-key" \
  -d '{"external_ref":"visit-1","full_name":"Asha Rao","phone":"+91 90000 00001","purpose":"Blood donation visit"}'
```

BloodConnect calls this API when a hospital sets the time for a donation
visit, and closes the token when the visit is completed or cancelled. Set
`SMARTQUEUE_URL=http://127.0.0.1:5001` and set `SMARTQUEUE_API_KEY` in the
BloodConnect `.env` file to the same value as `INTEGRATION_API_KEY` here.

## Blood donation option (BloodConnect)

SmartQueue is the main interface. A patient signs in or registers here once.
The **Blood Donation** link in the patient menu opens
`/patient/blood-donation`, where the patient can:

1. register as a blood donor (name, phone, blood group, date of birth, area,
   approximate location and consent),
2. see the verified hospitals with distance,
3. ask a hospital for a donation visit and cancel it,
4. see each visit with its time, place and queue token.

SmartQueue sends these actions to the BloodConnect API under
`/api/integration/donors/...` with the server key. The BloodConnect account
for that donor is created by SmartQueue with a random password, so the patient
never logs in to BloodConnect. Hospital staff still use BloodConnect to set
the visit time and place; when they do, BloodConnect asks SmartQueue for the
queue token that appears on the visit.

Settings in SmartQueue:

| Variable | Default | Meaning |
| --- | --- | --- |
| `BLOODCONNECT_URL` | `http://127.0.0.1:5000` (dev only) | BloodConnect API base URL. Empty turns the option off |
| `BLOODCONNECT_API_KEY` | `dev-smartqueue-key` (dev only) | Must match `INTEGRATION_API_KEY` in the BloodConnect `.env` |

## Deploy on Vercel

On Vercel, `wsgi.py` uses the production config. Set these environment
variables in the Vercel project:

| Variable | Why |
| --- | --- |
| `FLASK_SECRET_KEY` | Required in production. Use a long random value |
| `DATABASE_URL` | Optional. Without it, Vercel uses a temporary `/tmp` SQLite file |
| `INTEGRATION_API_KEY` | Shared key that BloodConnect sends to SmartQueue |
| `BLOODCONNECT_URL` | Public URL of the BloodConnect API. `127.0.0.1` does not work on Vercel |
| `BLOODCONNECT_API_KEY` | Same value as `INTEGRATION_API_KEY` in the BloodConnect `.env` |
| `ENABLE_DEMO_SEEDING` | Set to `1` to create demo accounts. Also set `DEMO_PATIENT_PASSWORD`, `DEMO_DOCTOR_PASSWORD` and `DEMO_RECEPTIONIST_PASSWORD` |

If `BLOODCONNECT_URL` is empty, the Blood Donation option is off and its menu
link is hidden.

## Tests

```bash
.venv/Scripts/python.exe -m unittest discover -s tests -p "test_*.py"
```
