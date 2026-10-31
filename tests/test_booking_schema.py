import pytest
from pydantic import ValidationError

from app.booking.booking_schema import AREAS, BUDGETS, PRIORITIES, SERVICE_IDS, SHIFTS, BookingDraft, normalize_phone

PRIORITY = PRIORITIES[0] if PRIORITIES else "any"
BUDGET = BUDGETS[0] if BUDGETS else "any"


def test_options_file_is_sane():
    assert len(SERVICE_IDS) == 30
    assert SHIFTS == ["Morning", "Day", "Afternoon", "Night"]
    assert len(set(AREAS)) == len(AREAS)
    assert "Baneshwor" in AREAS and "New Baneshwor" in AREAS


def test_missing_fields_in_asking_order():
    d = BookingDraft(service_id="plumbing")
    assert d.service_id == "plumbing"
    assert d.missing() == ["start_date", "shift", "area", "name", "phone", "priority", "budget"]
    assert not d.is_complete()


def test_city_is_fixed():
    assert BookingDraft().city == "Kathmandu"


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


def test_shift_matches_form_options():
    assert BookingDraft(shift="morning").shift == "Morning"
    with pytest.raises(ValidationError):
        BookingDraft(shift="Evening")      # not a form option


def test_area_must_be_a_form_option():
    assert BookingDraft(area="new baneshwor").area == "New Baneshwor"
    assert BookingDraft(area="Baneshwor").area == "Baneshwor"
    with pytest.raises(ValidationError):
        BookingDraft(area="Pokhara")


def test_dates():
    d = BookingDraft(start_date="2026-10-15", end_date="2026-10-17")
    assert d.end_date == "2026-10-17"
    for bad in ("13/10/2026", "2026-02-31"):
        with pytest.raises(ValidationError):
            BookingDraft(start_date=bad)
    with pytest.raises(ValidationError):
        BookingDraft(start_date="2026-10-17", end_date="2026-10-15")


def test_complete_draft():
    d = BookingDraft(service_id="plumbing", start_date="2026-10-15", shift="Afternoon",
                     area="Baneshwor", name="Sita", phone="+977-9800000000",
                     priority=PRIORITY, budget=BUDGET)
    assert d.is_complete()
    assert d.phone == "9800000000"


def test_priority_and_budget_options():
      assert PRIORITIES == ["Urgent", "Normal"]
      assert BUDGETS == ["Below 1 Lakh", "Below 5 Lakh", "Below 10 Lakh", "Below 25 Lakh", "Above 25 Lakh"]
      assert BookingDraft(priority="urgent").priority == "Urgent"
      assert BookingDraft(budget="below 5 lakh").budget == "Below 5 Lakh"
      with pytest.raises(ValidationError):
          BookingDraft(priority="Whenever")
      with pytest.raises(ValidationError):
          BookingDraft(budget="Below 2 Lakh")