import json
import re
from typing import Optional

from pydantic import BaseModel, field_validator

from data_loader import ROOT_DIR

# PROVISIONAL: align field names and REQUIRED with the real /book form.
REQUIRED = ["service_id", "date", "time", "area", "name", "phone"]
STATES = ("collecting", "confirming", "confirmed", "cancelled", "escalated")

with (ROOT_DIR / "services.json").open(encoding="utf-8") as f:
    SERVICE_IDS = {s["id"] for s in json.load(f)["services"]}


def normalize_phone(raw: str) -> str:
    """Accepts 98XXXXXXXX, +977-98XXXXXXXX or 977 98XXXXXXXX. Returns 10 digits."""
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("977") and len(digits) == 13:
        digits = digits[3:]
    if not re.fullmatch(r"9\d{9}", digits):
        raise ValueError("phone must be a 10-digit Nepali mobile number starting with 9")
    return digits


class BookingDraft(BaseModel):
    service_id: Optional[str] = None   # must be an id in services.json
    date: Optional[str] = None         # YYYY-MM-DD (validated on Day 3)
    time: Optional[str] = None         # HH:MM, 24-hour (validated on Day 3)
    area: Optional[str] = None
    address: Optional[str] = None
    name: Optional[str] = None
    phone: Optional[str] = None
    notes: Optional[str] = None

    @field_validator("service_id")
    @classmethod
    def _service_exists(cls, v):
        if v is not None and v not in SERVICE_IDS:
            raise ValueError(f"unknown service_id: {v}")
        return v

    @field_validator("phone")
    @classmethod
    def _phone_ok(cls, v):
        return None if v is None else normalize_phone(v)

    def missing(self) -> list[str]:
        return [f for f in REQUIRED if not getattr(self, f)]

    def is_complete(self) -> bool:
        return not self.missing()