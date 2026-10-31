from app.booking.slot_extractor import extract_service
from app.core.service_matcher import rank_services

QUERIES = [
    "my wall has a crack, I need it fixed",
    "I need a shelf put up on my wall",
    "book a car wash for tomorrow",
    "my water pipe burst and the kitchen is flooding right now",
    "I want a massage at home",
    "I need deep cleaning and pest control",
    "my father has chest pain, what medicine should he take",
]

for q in QUERIES:
    ranked, oos = rank_services(q)
    r = extract_service(q)
    print(f"\n{q!r}\n  -> {r.status} {r.value} {r.candidates}   (oos {oos:.2f})")
    for x in ranked:
        print(f"     {x['score']:.2f}  {x['service']['id']:24s} alias={x['alias']}")