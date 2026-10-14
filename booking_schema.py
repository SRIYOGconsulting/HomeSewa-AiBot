import json
import re
from datetime import date
from typing import Optional

from pydantic import BaseModel, field_validator, model_validator

from data_loader import ROOT_DIR

with (ROOT_DIR / "services.json").open(encoding="utf-8") as f:
    SERVICE_IDS = {s["id"] for s in json.load(f)["services"]}
with (ROOT_DIR / "form_options.json").open(encoding="utf-8") as f:
    OPTIONS = json.load(f)

CITY = OPTIONS["city"]
SHIFTS = OPTIONS["shifts"]
AREAS = OPTIONS["areas"]
PRIORITIES = OPTIONS["priority"]   # empty until copied from the form
BUDGETS = OPTIONS["budget"]        # empty until copied from the form

# The form's required fields, in the order the bot asks for them. City is fixed.
REQUIRED = ["service_id", "start_date", "shift", "area", "name", "phone", "priority", "budget"]
STATES = ("collecting", "confirming", "ready", "cancelled", "escalated")


def normalize_phone(raw: str) -> str:
    """Accepts 98XXXXXXXX, +977-98XXXXXXXX or 977 98XXXXXXXX. Returns 10 digits."""
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("977") and len(digits) == 13:
        digits = digits[3:]
    if not re.fullmatch(r"9\d{9}", digits):
        raise ValueError("phone must be a 10-digit Nepali mobile number starting with 9")
    return digits


def canonical(value: str, options: list[str]) -> Optional[str]:
    """Case-insensitive match against a dropdown's options. Returns the exact option text."""
    v = value.strip().lower()
    return next((o for o in options if o.lower() == v), None)


def _pick(value: Optional[str], options: list[str], label: str) -> Optional[str]:
    if value is None:
        return None
    if not options:                      # options not copied from the form yet
        return value.strip()
    match = canonical(value, options)
    if match is None:
        raise ValueError(f"unknown {label}: {value}")
    return match


class BookingDraft(BaseModel):
    service_id: Optional[str] = None   # an id in services.json
    start_date: Optional[str] = None   # YYYY-MM-DD, the date picker's value
    end_date: Optional[str] = None     # optional on the form; the bot does not ask for it
    shift: Optional[str] = None        # Morning | Day | Afternoon | Night
    city: str = CITY                   # fixed on the form
    area: Optional[str] = None         # one of the form's Area options
    name: Optional[str] = None
    phone: Optional[str] = None
    priority: Optional[str] = None     # one of the form's Priority options
    budget: Optional[str] = None       # one of the form's Budget options
    message: Optional[str] = None      # the form's Message box: notes, exact time, details

    @field_validator("service_id")
    @classmethod
    def _service_exists(cls, v):
        if v is not None and v not in SERVICE_IDS:
            raise ValueError(f"unknown service_id: {v}")
        return v

    @field_validator("start_date", "end_date")
    @classmethod
    def _iso_date(cls, v):
        if v is None:
            return v
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            raise ValueError("date must be YYYY-MM-DD")
        date.fromisoformat(v)            # rejects 2026-02-31
        return v

    @field_validator("shift")
    @classmethod
    def _shift_ok(cls, v):
        return _pick(v, SHIFTS, "shift")

    @field_validator("area")
    @classmethod
    def _area_ok(cls, v):
        return _pick(v, AREAS, "area")

    @field_validator("priority")
    @classmethod
    def _priority_ok(cls, v):
        return _pick(v, PRIORITIES, "priority")

    @field_validator("budget")
    @classmethod
    def _budget_ok(cls, v):
        return _pick(v, BUDGETS, "budget")

    @field_validator("phone")
    @classmethod
    def _phone_ok(cls, v):
        return None if v is None else normalize_phone(v)

    @model_validator(mode="after")
    def _dates_in_order(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date is before start_date")
        return self

    def missing(self) -> list[str]:
        return [f for f in REQUIRED if not getattr(self, f)]

    def is_complete(self) -> bool:
        return not self.missing()