"""The one place the booking flow calls to read a customer message.

USE_LLM_EXTRACTOR off (the default): rules only, exactly as before.
USE_LLM_EXTRACTOR on and a model set: hybrid (rules first, the model fills gaps).
If the model is missing or fails, the rules result is used, so a booking never breaks."""
from datetime import date
from typing import Optional

from app.config import USE_LLM_EXTRACTOR
from app.booking import llm_extractor
from app.booking.slot_extractor import Extraction, extract_slots as rule_extract


def extract_slots(text: str, today: date, expecting: Optional[str] = None) -> Extraction:
    if not USE_LLM_EXTRACTOR:
        return rule_extract(text, today, expecting)
    ex, _info = llm_extractor.extract_hybrid(text, today, expecting, mode="hybrid")
    return ex
