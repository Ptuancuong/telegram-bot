"""Send messages to Telegram via Bot API."""

import requests

from src import retry
from src.config import DRY_RUN, TELEGRAM_ADMIN_CHAT_ID, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_IDS

_SEPARATOR = "─" * 50


class DeliveryError(Exception):
    """Có người nhận không nhận được tin. `delivered` = số người ĐÃ nhận được."""

    def __init__(self, message: str, delivered: int):
        super().__init__(message)
        self.delivered = delivered


def send_message(text: str, silent: bool = False) -> None:
    """Tin nhắc và lời chúc: gửi cho mọi chat_id trong TELEGRAM_CHAT_IDS.

    `silent`: tin vẫn tới nhưng điện thoại không kêu chuông.
    """
    _send(TELEGRAM_CHAT_IDS, text, silent)


def send_warning(text: str) -> None:
    """Cảnh báo lỗi: chỉ gửi cho người quản lý bot.

    Chưa đặt TELEGRAM_ADMIN_CHAT_ID thì gửi cho mọi người nhận, để vẫn có người biết
    bot hỏng.
    """
    chat_ids = [TELEGRAM_ADMIN_CHAT_ID] if TELEGRAM_ADMIN_CHAT_ID else TELEGRAM_CHAT_IDS
    _send(chat_ids, text, silent=False)


def _send(chat_ids: list[str], text: str, silent: bool) -> None:
    """Send an HTML-formatted message to each chat. In DRY_RUN mode, prints instead.

    Lỗi ở một người nhận không chặn những người còn lại; thử hết rồi mới raise
    DeliveryError. Caller xem `delivered`: đã có người nhận thì không gửi lại.
    """
    if DRY_RUN:
        recipients = ", ".join(chat_ids) or "(chưa cấu hình)"
        print(f"[DRY_RUN] Telegram → {recipients}:\n{text}\n{_SEPARATOR}")
        return

    if not TELEGRAM_BOT_TOKEN or not chat_ids:
        raise ValueError(
            "TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set to send messages."
        )

    failures = []
    for chat_id in chat_ids:
        try:
            retry.call(lambda: _post(chat_id, text, silent))
        except Exception as exc:
            failures.append(f"người nhận …{chat_id[-4:]} ({_reason(exc)})")
    if failures:
        raise DeliveryError(
            "Telegram không gửi được cho " + ", ".join(failures),
            delivered=len(chat_ids) - len(failures),
        )


def _post(chat_id: str, text: str, silent: bool) -> None:
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_notification": silent,
    }
    resp = requests.post(url, json=payload, timeout=30)
    resp.raise_for_status()


def _reason(exc: Exception) -> str:
    """Mô tả lỗi ngắn gọn. Không dùng str(exc): chuỗi đó chứa URL có bot token."""
    response = getattr(exc, "response", None)
    if response is None:
        return type(exc).__name__
    try:
        return f"{response.status_code} {response.json()['description']}"
    except (ValueError, KeyError, TypeError):
        return f"HTTP {response.status_code}"
