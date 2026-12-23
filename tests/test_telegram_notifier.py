"""
@author: Ngoc Luong <ngocluongg0101@gmail.com>

The bot token is part of every Telegram URL and `requests` puts the URL in its errors: it must not reach the log.
"""

import logging
from types import SimpleNamespace
from datetime import datetime

import pytest
import requests

from src.notifications import telegram_notifier as tn

TOKEN = "123456:SECRETTOKEN"


def refused(url, **_):
    response = requests.Response()
    response.status_code, response.reason, response.url = 400, "Bad Request", url
    return response


def unreachable(url, **_):
    raise requests.ConnectionError(f"Max retries exceeded with url: {url}")


@pytest.mark.parametrize("post, expected", [(refused, "HTTPError (HTTP 400)"), (unreachable, "ConnectionError")])
def test_a_failure_is_logged_without_the_token(monkeypatch, caplog, tmp_path, post, expected):
    monkeypatch.setattr(tn, "ENABLE_TELEGRAM", True)
    monkeypatch.setattr(tn.requests, "post", post)
    photo = tmp_path / "a.jpg"
    photo.write_bytes(b"x")
    event = SimpleNamespace(track_id=1, confidence=0.9, timestamp=datetime(2026, 1, 1))
    notifier = tn.TelegramNotifier(TOKEN, "1")
    with caplog.at_level(logging.DEBUG):
        assert notifier.send_text("x") is False
        assert notifier.send_person_detected(event) is False
        assert notifier.send_person_detected_photo(event, str(photo)) is False
        assert notifier.send_alert("x") is False
        assert notifier.send_alert("x", str(photo)) is False
    assert caplog.text.count(expected) == 5
    assert "SECRETTOKEN" not in caplog.text
