"""Tests for the dedicated manual webhook file (config/webhooks.yaml)."""

import json

from fahad0xfinder import config as cfg


def _isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "WEBHOOKS_PATH", tmp_path / "webhooks.yaml")
    monkeypatch.setattr(cfg, "SETTINGS_PATH", tmp_path / "settings.json")
    monkeypatch.setattr(cfg, "ENV_PATH", tmp_path / ".env")
    for key in ("DISCORD_WEBHOOK_URL", "RECON_WEBHOOK_URL"):
        monkeypatch.delenv(key, raising=False)


def test_webhook_file_overrides_settings_json(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    (tmp_path / "settings.json").write_text(
        json.dumps({"discord_webhook_url": "https://hooks/programs", "recon_webhook_url": ""}),
        encoding="utf-8",
    )
    (tmp_path / "webhooks.yaml").write_text('recon_webhook_url: "https://hooks/recon"\n', encoding="utf-8")

    settings = cfg.load_settings()
    # Recon from the manual file; programs from settings.json (not overridden).
    assert settings.recon_webhook_url == "https://hooks/recon"
    assert settings.discord_webhook_url == "https://hooks/programs"


def test_webhook_file_alias_discord_webhook_url(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    (tmp_path / "webhooks.yaml").write_text('discord_webhook_url: "https://hooks/alias"\n', encoding="utf-8")
    assert cfg.load_settings().discord_webhook_url == "https://hooks/alias"


def test_empty_webhook_file_does_not_override(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    (tmp_path / "settings.json").write_text(json.dumps({"recon_webhook_url": "https://hooks/recon"}), encoding="utf-8")
    (tmp_path / "webhooks.yaml").write_text("# only comments\nrecon_webhook_url: \"\"\n", encoding="utf-8")
    assert cfg.load_settings().recon_webhook_url == "https://hooks/recon"


def test_save_webhooks_roundtrip_and_clear(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    cfg.save_webhooks(programs_webhook_url="https://hooks/p", recon_webhook_url="https://hooks/r")
    data = cfg.load_webhook_file()
    assert data["programs_webhook_url"] == "https://hooks/p"
    assert data["recon_webhook_url"] == "https://hooks/r"

    cfg.save_webhooks(clear_recon=True)
    data = cfg.load_webhook_file()
    assert "recon_webhook_url" not in data
    assert data["programs_webhook_url"] == "https://hooks/p"

    cfg.save_webhooks(clear_programs=True)
    assert cfg.load_webhook_file() == {}
