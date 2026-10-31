import threading

from app.booking.booking_schema import BookingDraft
from app.booking.session_store import Session, SessionStore


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def advance(self, seconds):
        self.t += seconds


def make(ttl=100, max_sessions=1000):
    clock = FakeClock()
    return SessionStore(ttl=ttl, max_sessions=max_sessions, clock=clock), clock


def test_new_session_has_id_and_empty_draft():
    store, _ = make()
    s = store.get_or_create(None)
    assert len(s.id) >= 16
    assert s.state is None
    assert len(s.draft.missing()) == 8


def test_same_id_returns_same_session():
    store, _ = make()
    s = store.get_or_create(None)
    assert store.get_or_create(s.id) is s


def test_unknown_id_gets_a_new_session():
    store, _ = make()
    s = store.get_or_create("made-up-id")
    assert s.id != "made-up-id"


def test_expired_session_is_replaced():
    store, clock = make(ttl=100)
    s = store.get_or_create(None)
    clock.advance(101)
    s2 = store.get_or_create(s.id)
    assert s2.id != s.id
    assert len(store) == 1


def test_activity_extends_life():
    store, clock = make(ttl=100)
    s = store.get_or_create(None)
    clock.advance(60)
    store.get_or_create(s.id)
    clock.advance(60)
    assert store.get_or_create(s.id) is s


def test_sessions_are_isolated():
    store, _ = make()
    a, b = store.get_or_create(None), store.get_or_create(None)
    a.state = "confirming"
    a.draft = BookingDraft(service_id="plumbing")
    assert b.state is None
    assert b.draft.service_id is None


def test_max_sessions_evicts_oldest():
    store, clock = make(ttl=10_000, max_sessions=3)
    first = store.get_or_create(None)
    for _ in range(3):
        clock.advance(1)
        store.get_or_create(None)
    assert len(store) == 3
    assert store.get_or_create(first.id).id != first.id  # first was evicted


def test_purge_removes_expired():
    store, clock = make(ttl=100)
    for _ in range(3):
        store.get_or_create(None)
    clock.advance(101)
    assert store.purge() == 3
    assert len(store) == 0


def test_delete():
    store, _ = make()
    s = store.get_or_create(None)
    store.delete(s.id)
    assert len(store) == 0


def test_prefill_only_when_confirmed():
    s = Session(id="x", draft=BookingDraft(service_id="plumbing", name="Sita"))
    for state in (None, "collecting", "confirming", "cancelled", "escalated"):
        s.state = state
        assert s.prefill() is None
    s.state = "ready"
    assert s.prefill() == {"city": "Kathmandu", "service_id": "plumbing", "name": "Sita"}


def test_concurrent_creation_gives_unique_ids():
    store, _ = make()
    ids = []

    def work():
        ids.append(store.get_or_create(None).id)

    threads = [threading.Thread(target=work) for _ in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(set(ids)) == 50
    assert len(store) == 50