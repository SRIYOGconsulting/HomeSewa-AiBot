import pytest
from pydantic import ValidationError

from booking_schema import BookingDraft, normalize_phone


def test_valid_service_and_missing_fields():
    d = BookingDraft(service_id="plumbing")
    assert d.service_id == "plumbing"
    assert d.missing() == ["date", "time", "area", "name", "phone"]
    assert not d.is_complete()


def test_unknown_service_rejected():
    with pytest.raises(ValidationError):
        BookingDraft(service_id="car-wash")


@pytest.mark.parametrize("raw", ["9800000000", "+977-9800000000", "977 9800000000", "98 0000 0000"])
def test_phone_normalized(raw):
    assert normalize_phone(raw) == "9800000000"


@pytest.mark.parametrize("raw", ["12345", "0123456789", "98000000"])
def test_phone_rejected(raw):
    with pytest.raises(ValueError):
        normalize_phone(raw)


def test_complete_draft():
    d = BookingDraft(service_id="plumbing", date="2026-10-13", time="17:00",
                     area="Baneshwor", name="Sita", phone="+977-9800000000")
    assert d.is_complete()
    assert d.phone == "9800000000"