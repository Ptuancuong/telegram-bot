"""Tests for retry.py — thử lại lỗi tạm thời, không thử lại lỗi thật."""

import json

import pytest
import requests

from src import retry


def _http_error(status, body=None, headers=None):
    response = requests.Response()
    response.status_code = status
    response._content = json.dumps(body or {}).encode()
    response.headers.update(headers or {})
    return requests.HTTPError(response=response)


def _failing(*errors):
    """Hàm lần lượt raise từng lỗi rồi trả 'ok'. `calls` đếm số lần được gọi."""
    queue = list(errors)

    def fn():
        fn.calls += 1
        if queue:
            raise queue.pop(0)
        return "ok"

    fn.calls = 0
    return fn


@pytest.mark.parametrize("error", [
    _http_error(429), _http_error(500), _http_error(503),
    requests.ConnectionError(), requests.ReadTimeout(),
])
def test_transient_error_is_retried(error, sleeps):
    fn = _failing(error, error)
    assert retry.call(fn) == "ok"
    assert fn.calls == 3
    assert sleeps == [2, 6]


@pytest.mark.parametrize("error", [_http_error(400), _http_error(403), ValueError("bug")])
def test_permanent_error_is_raised_immediately(error, sleeps):
    fn = _failing(error)
    with pytest.raises(type(error)):
        retry.call(fn)
    assert fn.calls == 1 and sleeps == []


def test_gives_up_after_three_attempts():
    fn = _failing(*[_http_error(503)] * 5)
    with pytest.raises(requests.HTTPError):
        retry.call(fn)
    assert fn.calls == 3


@pytest.mark.parametrize("error, wait", [
    (_http_error(429, headers={"Retry-After": "17"}), 17),
    (_http_error(429, {"ok": False, "parameters": {"retry_after": 9}}), 9),  # kiểu Telegram
    (_http_error(429, headers={"Retry-After": "9999"}), 60),                 # không chờ quá 1 phút
    (_http_error(503, headers={"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}), 2),
])
def test_waits_as_long_as_the_server_asks(error, wait, sleeps):
    assert retry.call(_failing(error)) == "ok"
    assert sleeps == [wait]
