"""Tests for telegram.py — DRY_RUN suppresses requests, missing token raises,
lỗi ở 1 người nhận, thử lại khi Telegram quá tải, không lộ token."""

import json
import sys
import types
from unittest.mock import patch, MagicMock

import pytest
import requests


# ---------------------------------------------------------------------------
# Helpers: gắn module 'requests' giả vào src.telegram để không gọi mạng thật.
# Không đụng sys.modules["requests"]: src.retry cần các lớp lỗi của requests thật.
# ---------------------------------------------------------------------------

def _make_fake_requests():
    """Create a minimal fake requests module with a post() stub."""
    fake = types.ModuleType("requests")
    fake.post = MagicMock()
    return fake


def _reload_telegram(dry_run: bool, token: str = "", chat_id: str = "", admin_id: str = ""):
    """Force-reload src.telegram with specific config values and fake requests."""
    fake_requests = _make_fake_requests()

    # Remove cached src modules so fresh import picks up patched env
    for mod in list(sys.modules.keys()):
        if mod in ("src.telegram", "src.config"):
            del sys.modules[mod]

    with patch.dict("os.environ", {
        "DRY_RUN": "1" if dry_run else "0",
        "TELEGRAM_BOT_TOKEN": token,
        "TELEGRAM_CHAT_ID": chat_id,
        "TELEGRAM_ADMIN_CHAT_ID": admin_id,
    }):
        import src.config  # noqa: F401
        import src.telegram as tg
        # Bind the fake requests into the loaded module's namespace
        tg.requests = fake_requests
        return tg, fake_requests


def _cleanup():
    for mod in list(sys.modules.keys()):
        if mod in ("src.telegram", "src.config"):
            del sys.modules[mod]


# ---------------------------------------------------------------------------
# DRY_RUN=True: requests.post must NOT be called
# ---------------------------------------------------------------------------

def test_dry_run_does_not_call_requests_post(capsys):
    tg, fake_req = _reload_telegram(dry_run=True, token="", chat_id="")
    try:
        tg.send_message("Hello dry run")
        fake_req.post.assert_not_called()
    finally:
        _cleanup()


def test_dry_run_prints_to_stdout(capsys):
    tg, _ = _reload_telegram(dry_run=True, token="", chat_id="")
    try:
        tg.send_message("My test message")
        captured = capsys.readouterr()
        assert "My test message" in captured.out
        assert "[DRY_RUN]" in captured.out
    finally:
        _cleanup()


def test_dry_run_does_not_raise_with_empty_token():
    """In DRY_RUN mode, missing token/chat_id must NOT raise ValueError."""
    tg, _ = _reload_telegram(dry_run=True, token="", chat_id="")
    try:
        tg.send_message("test")  # must not raise
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# Non-DRY_RUN + missing credentials: must raise ValueError
# ---------------------------------------------------------------------------

def test_missing_token_raises_value_error():
    tg, _ = _reload_telegram(dry_run=False, token="", chat_id="")
    try:
        with pytest.raises(ValueError, match="TELEGRAM_BOT_TOKEN"):
            tg.send_message("test")
    finally:
        _cleanup()


def test_missing_chat_id_raises_value_error():
    tg, _ = _reload_telegram(dry_run=False, token="fake-token", chat_id="")
    try:
        with pytest.raises(ValueError):
            tg.send_message("test")
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# Non-DRY_RUN + valid credentials: requests.post IS called with correct args
# ---------------------------------------------------------------------------

def test_send_calls_requests_post_with_correct_url():
    tg, fake_req = _reload_telegram(dry_run=False, token="mytoken", chat_id="mychat")
    try:
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        fake_req.post.return_value = mock_resp
        tg.send_message("<b>Hello</b>")
        fake_req.post.assert_called_once()
        call_args = fake_req.post.call_args
        url = call_args[0][0]
        assert "mytoken" in url
        assert "sendMessage" in url
    finally:
        _cleanup()


def test_send_uses_html_parse_mode():
    tg, fake_req = _reload_telegram(dry_run=False, token="mytoken", chat_id="mychat")
    try:
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        fake_req.post.return_value = mock_resp
        tg.send_message("test")
        payload = fake_req.post.call_args[1]["json"]
        assert payload.get("parse_mode") == "HTML"
    finally:
        _cleanup()


def test_send_sets_correct_chat_id():
    tg, fake_req = _reload_telegram(dry_run=False, token="mytoken", chat_id="chat123")
    try:
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        fake_req.post.return_value = mock_resp
        tg.send_message("test")
        payload = fake_req.post.call_args[1]["json"]
        assert payload.get("chat_id") == "chat123"
    finally:
        _cleanup()


def test_send_passes_text():
    tg, fake_req = _reload_telegram(dry_run=False, token="mytoken", chat_id="mychat")
    try:
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        fake_req.post.return_value = mock_resp
        tg.send_message("<b>actual content</b>")
        payload = fake_req.post.call_args[1]["json"]
        assert payload.get("text") == "<b>actual content</b>"
    finally:
        _cleanup()


@pytest.mark.parametrize("kwargs, silent", [({}, False), ({"silent": True}, True)])
def test_send_silent_only_when_asked(kwargs, silent):
    tg, fake_req = _reload_telegram(dry_run=False, token="mytoken", chat_id="111,222")
    try:
        tg.send_message("hi", **kwargs)
        sent = [c[1]["json"]["disable_notification"] for c in fake_req.post.call_args_list]
        assert sent == [silent, silent]
    finally:
        _cleanup()


def test_send_to_multiple_recipients():
    """TELEGRAM_CHAT_ID nhiều id ngăn bằng dấu phẩy → gửi cho từng người."""
    tg, fake_req = _reload_telegram(dry_run=False, token="mytoken", chat_id="111, 222 ,333")
    try:
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        fake_req.post.return_value = mock_resp
        tg.send_message("hi")
        assert fake_req.post.call_count == 3
        sent_ids = [c[1]["json"]["chat_id"] for c in fake_req.post.call_args_list]
        assert sent_ids == ["111", "222", "333"]
    finally:
        _cleanup()


@pytest.mark.parametrize("admin_id, warned", [("222", ["222"]), ("", ["111", "222"])])
def test_warning_goes_only_to_admin_and_wishes_to_everyone(admin_id, warned):
    """Chưa đặt người quản lý thì cảnh báo gửi cho tất cả, để vẫn có người biết bot hỏng."""
    tg, fake_req = _reload_telegram(dry_run=False, token="mytoken", chat_id="111,222", admin_id=admin_id)
    try:
        tg.send_warning("bot lỗi")
        tg.send_message("lời chúc")
        sent = [c[1]["json"] for c in fake_req.post.call_args_list]
        assert [p["chat_id"] for p in sent if p["text"] == "bot lỗi"] == warned
        assert [p["chat_id"] for p in sent if p["text"] == "lời chúc"] == ["111", "222"]
        assert not any(p["disable_notification"] for p in sent)  # cảnh báo vẫn kêu chuông
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# Lỗi khi gửi
# ---------------------------------------------------------------------------

def _response(status, body=None):
    resp = requests.Response()
    resp.status_code = status
    resp._content = json.dumps(body or {}).encode()
    resp.url = "https://api.telegram.org/botmytoken/sendMessage"
    return resp


def _send_with(responses, chat_id="mychat"):
    """Gửi 1 tin với các phản hồi cho trước. Trả về (lỗi hoặc None, các chat_id đã gọi)."""
    tg, fake_req = _reload_telegram(dry_run=False, token="mytoken", chat_id=chat_id)
    fake_req.post.side_effect = responses
    error = None
    try:
        tg.send_message("test")
    except tg.DeliveryError as exc:
        error = exc
    finally:
        _cleanup()
    return error, [c[1]["json"]["chat_id"] for c in fake_req.post.call_args_list]


def test_http_error_is_reported_without_token():
    """URL trong lỗi của requests chứa bot token, không được để lọt ra log/cảnh báo."""
    error, _ = _send_with([_response(400, {"description": "Bad Request: chat not found"})])
    assert error.delivered == 0
    assert "Bad Request: chat not found" in str(error)
    assert "mytoken" not in str(error)


def test_network_error_is_reported_without_token():
    boom = requests.ConnectionError("Max retries exceeded with url: /botmytoken/sendMessage")
    error, calls = _send_with([boom, boom, boom])
    assert len(calls) == 3
    assert "ConnectionError" in str(error) and "mytoken" not in str(error)


def test_retries_when_telegram_is_busy(sleeps):
    busy = _response(429, {"parameters": {"retry_after": 11}})
    error, calls = _send_with([busy, _response(200)])
    assert error is None
    assert len(calls) == 2 and sleeps == [11]


def test_one_bad_recipient_does_not_block_the_others():
    blocked = _response(403, {"description": "Forbidden: bot was blocked by the user"})
    error, calls = _send_with([_response(200), blocked, _response(200)], chat_id="1111,2222,3333")
    assert calls == ["1111", "2222", "3333"]
    assert error.delivered == 2
    assert "2222" in str(error) and "1111" not in str(error)
