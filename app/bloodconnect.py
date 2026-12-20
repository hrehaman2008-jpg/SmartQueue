"""Small client for the BloodConnect donor API.

SmartQueue is the main interface: a patient logs in here once. The "Blood
donation" option registers the patient as a donor in BloodConnect through
a server-to-server key, so no BloodConnect password is needed.
"""

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from flask import current_app


class BloodConnectError(Exception):
    """A readable error from BloodConnect (or from a failed connection)."""

    def __init__(self, message, status=None, code=None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


def enabled():
    return bool((current_app.config.get("BLOODCONNECT_URL") or "").strip())


def _request(method, path, payload=None):
    base = (current_app.config.get("BLOODCONNECT_URL") or "").strip().rstrip("/")
    if not base:
        raise BloodConnectError("Blood donation is not available right now.")

    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Accept": "application/json",
        "X-API-Key": current_app.config.get("BLOODCONNECT_API_KEY") or "",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"

    request = Request(base + path, data=data, headers=headers, method=method)
    try:
        with urlopen(request, timeout=5) as response:
            raw = response.read()
            return json.loads(raw) if raw else {}
    except HTTPError as err:
        raw = err.read()
        try:
            body = json.loads(raw)
        except ValueError:
            body = {}
        message = body.get("error") or "BloodConnect could not complete the request."
        fields = body.get("fields")
        if isinstance(fields, dict) and fields:
            message = "; ".join(str(value) for value in fields.values())
        raise BloodConnectError(message, err.code, body.get("code")) from None
    except (URLError, OSError, ValueError):
        raise BloodConnectError("BloodConnect is not reachable right now.") from None


def get_donor(external_ref):
    """Return {'donor': ..., 'consent': ...}. Raises status 404 when not registered."""
    return _request("GET", f"/api/integration/donors/{external_ref}")


def register_donor(external_ref, data):
    """Create or update the donor profile, with consent when data['consent'] is true."""
    return _request(
        "POST", "/api/integration/donors", {"external_ref": str(external_ref), **data}
    )


def blood_availability():
    """Approved hospitals with their blood bank room, floor and units per group."""
    return _request("GET", "/api/integration/blood-availability")["hospitals"]


def hospitals(external_ref):
    return _request("GET", f"/api/integration/donors/{external_ref}/hospitals")["hospitals"]


def visits(external_ref):
    return _request("GET", f"/api/integration/donors/{external_ref}/visits")["visits"]


def request_visit(external_ref, hospital_id):
    return _request(
        "POST",
        f"/api/integration/donors/{external_ref}/visits",
        {"hospital_id": str(hospital_id)},
    )


def cancel_visit(external_ref, visit_id):
    return _request(
        "POST", f"/api/integration/donors/{external_ref}/visits/{visit_id}/cancel"
    )
