"""Sổ gửi trong ngày — lớp chống gửi lặp thứ hai, không phụ thuộc Google Sheet.

sent_log vẫn là nơi chống trùng chính. Nhưng khi Sheet đọc được mà KHÔNG ghi được
(đã xảy ra 19–28/11/2026: bot mất quyền Editor), mọi lần chạy sau đều tưởng là
chưa gửi. Sổ này là 1 file nhỏ, được GitHub Actions cache giữ lại giữa các lần
chạy (xem daily.yml), nên các lần chạy sau vẫn biết.

Repo công khai nên file chỉ chứa mã băm, không chứa tên khách. Không đặt
LEDGER_FILE (chạy local) thì sổ tắt: has() luôn False, add() không làm gì.
"""

from __future__ import annotations

import hmac
from pathlib import Path

from src.config import LEDGER_FILE, TELEGRAM_BOT_TOKEN, today_vn


def has(key: tuple[str, ...]) -> bool:
    return _digest(key) in _read()


def add(key: tuple[str, ...]) -> None:
    if not LEDGER_FILE:
        return
    entries = sorted(_read() | {_digest(key)})
    Path(LEDGER_FILE).write_text("\n".join([today_vn().isoformat(), *entries]), encoding="utf-8")


def _read() -> set[str]:
    """Các mã băm đã ghi hôm nay. Dòng đầu file là ngày; sổ của ngày khác coi như trống."""
    if not LEDGER_FILE or not Path(LEDGER_FILE).exists():
        return set()
    lines = Path(LEDGER_FILE).read_text(encoding="utf-8").split()
    return set(lines[1:]) if lines and lines[0] == today_vn().isoformat() else set()


def _digest(key: tuple[str, ...]) -> str:
    # Khoá bằng bot token (bí mật) để không ai dò ngược được tên khách từ mã băm.
    return hmac.new(TELEGRAM_BOT_TOKEN.encode(), "\x1f".join(key).encode(), "sha256").hexdigest()
