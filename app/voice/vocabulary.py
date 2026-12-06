"""The words the speech model is told about, in one place.

AREA_WORDS     every area the chatbot serves (the same list as slot_extractor._AREA_NAMES, with the two common
               spellings Boudha and Kalimati). The text clean-up in postprocess.py uses all of them.
PROMPT_AREAS   the same areas, most popular first. The speech model's prompt has room for only about 220 tokens,
               so only the first PROMPT_AREA_COUNT areas go into it. Run  python -m scripts.prompt_budget
               to find the right number whenever you add areas or services.
tests/test_voice_vocabulary.py fails if this list and the chatbot's own area list drift apart.
"""

SERVICE_WORDS = ["plumber", "electrician", "geyser", "pest control", "deep cleaning", "air conditioner",
                 "washing machine", "salon at home", "carpenter", "painter", "gardener"]

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

PROMPT_AREAS = [
    "Thamel", "Baneshwor", "New Baneshwor", "Kalanki", "Koteshwor", "Chabahil", "Patan", "Lagankhel",
    "Pulchowk", "Kupandole", "Jawalakhel", "Satdobato", "Sanepa", "Baluwatar", "Lazimpat", "Maharajgunj",
    "Samakhusi", "Gongabu", "Balaju", "Boudha", "Bhaktapur", "Kirtipur", "Thankot", "Tripureshwor",
    "Putalisadak", "Sundhara", "New Road", "Durbar Marg", "Asan", "Swayambhu", "Sitapaila", "Teku",
    "Kalimati", "Kamalpokhari", "Gyaneshwor", "Sinamangal", "Jorpati", "Gwarko", "Imadol", "Bhaisepati",
    "Budhanilkantha", "Suryabinayak", "Thimi", "Tokha", "Basundhara", "Dhapasi", "Sukedhara", "Ranibari",
    "Gaushala", "Ekantakuna", "Godawari", "Thaiba", "Hirisiddhi", "Changunarayan", "Chundevi", "Khusibu",
    "Kamalbinayak", "Machhapokhari", "Mangal Bazar", "Naikap", "Nayabazar",
]
AREA_WORDS = sorted(PROMPT_AREAS)

PROMPT_AREA_COUNT = 32      # set by  python -m scripts.prompt_budget


def build_prompt(area_count: int = None) -> str:
    n = PROMPT_AREA_COUNT if area_count is None else area_count
    return ("HomeSewa home services in Kathmandu. Services: " + ", ".join(SERVICE_WORDS)
            + ". Days: " + ", ".join(WEEKDAYS)
            + ". Areas: " + ", ".join(PROMPT_AREAS[:n]) + ".")


PROMPT_TEXT = build_prompt()
HOTWORDS = ", ".join(AREA_WORDS + SERVICE_WORDS)        # only used by scripts/voice_eval.py --vocab hotwords