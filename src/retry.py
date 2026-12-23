"""Thử lại khi dịch vụ ngoài (Gemini, Telegram, Google Sheets) lỗi tạm thời."""

from __future__ import annotations

import time
from typing import Callable, TypeVar

import requests

T = TypeVar("T")

_TRANSIENT_STATUS = {429, 500, 502, 503, 504}
_MAX_WAIT = 60


def call(fn: Callable[[], T], attempts: int = 3) -> T:
    """Gọi fn(); lỗi tạm thời (mạng, 429, 5xx) thì chờ rồi thử lại, lỗi khác raise ngay.

    Chờ đúng số giây máy chủ yêu cầu; máy chủ không nói gì thì 2s, rồi 6s.
    """
    for attempt in range(attempts - 1):
        try:
            return fn()
        except Exception as exc:
            if not _is_transient(exc):
                raise
            time.sleep(min(_requested_wait(exc) or 2 * 3**attempt, _MAX_WAIT))
    return fn()


def _is_transient(exc: Exception) -> bool:
    # requests.HTTPError và gspread APIError đều mang theo `.response`.
    response = getattr(exc, "response", None)
    if response is not None:
        return response.status_code in _TRANSIENT_STATUS
    return isinstance(exc, (requests.ConnectionError, requests.Timeout))


def _requested_wait(exc: Exception) -> float:
    """Số giây máy chủ bảo phải chờ: header Retry-After, hoặc retry_after của Telegram."""
    response = getattr(exc, "response", None)
    if response is None:
        return 0
    try:
        return float(
            response.headers.get("Retry-After") or response.json()["parameters"]["retry_after"]
        )
    except (ValueError, KeyError, TypeError):
        return 0
