import pytest

from app.config import Settings
from app.seed import DemoSeedRefused, seed_demo
from app.store import MemoryStore


def test_seed_refused_in_production_even_if_settings_are_bypassed():
    # Defence in depth: Settings already refuses this combination; the seed checks again.
    unsafe = Settings.model_construct(environment="production", demo_seed=True, demo_password="x")
    store = MemoryStore()
    with pytest.raises(DemoSeedRefused):
        seed_demo(store, unsafe)
    assert store.select("tenants") == []


def test_seed_creates_synthetic_data_once(settings):
    store = MemoryStore()
    assert seed_demo(store, settings) is True
    assert seed_demo(store, settings) is False  # idempotent
    assert len(store.select("tenants")) == 2
    assert len(store.select("users")) == 6
    assert len(store.select("agents")) == 4
    assert len(store.select("tools")) == 3
    assert len(store.select("knowledge_sources")) == 3


def test_demo_emails_use_reserved_example_domains(store):
    emails = [u["email"] for u in store.select("users")]
    assert all(e.endswith((".example",)) for e in emails)


def test_demo_password_is_not_stored_in_plain_text(settings, store):
    raw = settings.demo_password.get_secret_value()
    assert all(raw not in u["password_hash"] for u in store.select("users"))
