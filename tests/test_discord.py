"""Tests for Discord notifications (mocked HTTP)."""

from unittest import mock

from fahad0xfinder.notifications.discord import DiscordNotifier


class FakeResponse:
    def __init__(self, status_code=200, json_data=None, text=""):
        self.status_code = status_code
        self._json = json_data or {}
        self.text = text

    def json(self):
        return self._json


def test_successful_send():
    notifier = DiscordNotifier("https://discord.example/webhook", enabled=True)
    with mock.patch("httpx.Client.post", return_value=FakeResponse(204)):
        ok, err = notifier.test()
    assert ok is True
    assert err == ""


def test_failure_reports_error():
    notifier = DiscordNotifier("https://discord.example/webhook", enabled=True)
    with mock.patch(
        "httpx.Client.post",
        return_value=FakeResponse(404, json_data={"message": "Unknown Webhook"}),
    ):
        ok, err = notifier.test()
    assert ok is False
    assert "404" in err


def test_disabled_notifier():
    notifier = DiscordNotifier("https://discord.example/webhook", enabled=False)
    ok, err = notifier.test()
    assert ok is False
    assert "disabled" in err.lower()


def test_missing_webhook():
    notifier = DiscordNotifier("", enabled=True)
    ok, err = notifier.test()
    assert ok is False
