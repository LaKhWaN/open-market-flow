from omf.config.live import ScoringConfigStore
from omf.config.loader import config_hash
from omf.config.schema import ScoringConfig, StrengthConfig


def test_current_and_replace_notify_listeners() -> None:
    store = ScoringConfigStore(ScoringConfig())
    assert store.current() == (ScoringConfig(), config_hash(ScoringConfig()))
    seen: list[tuple[float, str]] = []
    unsubscribe = store.add_listener(lambda cfg, h: seen.append((cfg.strength.k, h)))
    new = ScoringConfig(strength=StrengthConfig(k=3.0))
    new_hash = store.replace(new)
    assert new_hash == config_hash(new)
    assert store.current() == (new, new_hash)
    assert seen == [(3.0, new_hash)]
    unsubscribe()
    store.replace(ScoringConfig())
    assert len(seen) == 1
