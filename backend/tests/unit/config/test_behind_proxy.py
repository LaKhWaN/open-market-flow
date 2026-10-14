from omf.config.loader import EnvSettings, default_config_dir, load_config


def test_behind_proxy_defaults_false() -> None:
    cfg = load_config(default_config_dir(), env=EnvSettings())
    assert cfg.app.server.behind_proxy is False


def test_trust_proxy_env_sets_behind_proxy() -> None:
    cfg = load_config(default_config_dir(), env=EnvSettings(omf_trust_proxy=True))
    assert cfg.app.server.behind_proxy is True
    assert (
        cfg.app.server.host == "127.0.0.1"
    )  # the yaml host is untouched; `omf serve --host` decides the bind


def test_trust_proxy_env_parses_one(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("OMF_TRUST_PROXY", "1")
    assert EnvSettings().omf_trust_proxy is True
