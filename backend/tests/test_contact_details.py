"""Check the mobiles and emails we accept."""

import pytest

from backend.tests.line import APPLICATION, CALLBACK, Line


@pytest.mark.parametrize(
    "mobile",
    ["98000 00101", "9800000101", "+91 98000 00101", "+919800000101"]
    + ["+91-98000-00101", " 98000-00101 "]
    + ["9 8 0 0 0 0 0 1 0 1", "+9 1 9 8 0 0 0 0 0 1 0 1"],
)
def test_every_mobile_is_saved_the_same_way(mobile):
    line = Line()
    line.ready_for("IB-VOYAGER")
    applied = line.save("application", **{**APPLICATION, "mobile": mobile})
    callback = {**CALLBACK, "mobile": mobile}
    line.agree_to(callback)
    booked = line.save("callback", **callback)
    assert applied.json()["mobile"] == booked.json()["mobile"] == "+91 98000 00101"


@pytest.mark.parametrize(
    "mobile",
    ["58000 00101", "98000 0010", "+44 7700 900123", "+1 202 555 0143", "", "none"]
    + ["98000 001011", "2345 6789 0123", "91 98000 00101", "+91 58000 00101"],
)
def test_other_numbers_are_refused(mobile):
    line = Line()
    line.ready_for("IB-VOYAGER")
    for action, details in {"application": APPLICATION, "callback": CALLBACK}.items():
        response = line.lakshmi(action, **{**details, "mobile": mobile})
        assert response.status_code == 422
        assert response.json() == {
            "detail": "That isn't an Indian mobile number. "
            "Please give me ten digits, starting with 6, 7, 8 or 9.",
            "fields": ["mobile"],
        }


@pytest.mark.parametrize("email", ["asha@example.com", "a.b+cards@mail.example.co.in"])
def test_well_formed_emails_are_accepted(email):
    line = Line()
    line.ready_for("IB-VOYAGER")
    line.said(f"Your email is {email}.", speaker="lakshmi")
    response = line.save("application", **{**APPLICATION, "email": f" {email} "})
    assert response.json()["email"] == email


@pytest.mark.parametrize(
    "email",
    ["asha", "asha@", "@example.com", "asha@example", "asha menon@example.com"]
    + ["asha@@example.com", "asha..menon@example.com", "asha at example dot com"]
    + ["asha@example.com, rohan@example.com", "234567890123@example.com"],
)
def test_other_emails_are_refused(email):
    line = Line()
    line.ready_for("IB-VOYAGER")
    response = line.save("application", **{**APPLICATION, "email": email})
    assert response.status_code == 422
    assert "email" in response.json()["detail"]
