"""Orchestrator: load → scan → render → send → log."""

import html
import sys
import time

from src import ledger
from src.config import DRY_RUN, today_vn
from src.events import scan_events
from src.messages import build_messages
from src.salutation import get_salutation
from src.sheets import append_sent_rows, load_customers, load_sent_log
from src.telegram import DeliveryError, send_message, send_warning

# Nghỉ giữa 2 tin: Telegram cho khoảng 1 tin/giây mỗi chat, Google Sheets 60 lượt ghi/phút.
_PAUSE_SECONDS = 1


def main() -> None:
    try:
        problems = _run()
    except Exception as exc:
        _warn_once(
            "Bot gặp lỗi nên hôm nay có thể thiếu tin nhắc. Bot sẽ tự thử lại ở các "
            f"lần chạy sau trong ngày.\n\n{exc!r}"
        )
        raise

    if problems:
        _warn_once("\n\n".join(problems))
        sys.exit(1)  # để GitHub Actions cũng báo đỏ
    print("[INFO] Done.")


def _run() -> list[str]:
    """Gửi mọi tin của hôm nay. Trả về các vấn đề cần người dùng xử lý."""
    today = today_vn()
    print(f"[INFO] Starting customer care bot — {today} — DRY_RUN={DRY_RUN}")

    customers = load_customers()
    print(f"[INFO] Active customers: {len(customers)}")

    sent_log = load_sent_log()
    print(f"[INFO] Sent log entries: {len(sent_log)}")

    events = [e for e in scan_events(customers, sent_log) if not ledger.has(e.key)]
    print(f"[INFO] Events to notify: {len(events)}")

    if not events:
        print("[INFO] Nothing to send today.")
        return []

    texts = build_messages([(e, get_salutation(e.customer)) for e in events])
    problems: list[str] = []
    unlogged: list[dict] = []  # đã gửi nhưng chưa ghi được vào sent_log
    log_error = None

    for number, (event, text) in enumerate(zip(events, texts), start=1):
        if number > 1 and not DRY_RUN:
            time.sleep(_PAUSE_SECONDS)

        try:
            send_message(text, silent=number > 1)  # ngày Tết 67 tin: chỉ tin đầu kêu chuông
        except DeliveryError as exc:
            problems.append(str(exc))
            if not exc.delivered:
                continue  # chưa ai nhận được → không ghi log, lần chạy sau gửi lại

        # Repo công khai nên log Actions ai cũng xem được: không in tên khách.
        print(f"[INFO] Sent {number}/{len(events)} | {event.event_type} | {event.notify_type} | {event.year}")
        if DRY_RUN:
            continue

        # Ghi nhận NGAY sau từng tin. Bot có dừng giữa chừng thì lần chạy sau chỉ
        # gửi phần còn thiếu, không gửi lại từ đầu.
        ledger.add(event.key)
        unlogged.append(
            {
                "date_sent": today.isoformat(),
                "customer_name": event.key[0],
                "event_type": event.event_type,
                "notify_type": event.notify_type,
                "year": event.year,
            }
        )
        try:
            append_sent_rows(unlogged)
            unlogged = []
        except Exception as exc:  # dòng chưa ghi được sẽ thử lại cùng tin kế tiếp
            log_error = exc
            print(f"[WARN] Chưa ghi được sent_log: {exc!r}")

    if unlogged:
        problems.append(
            f"Đã gửi {len(unlogged)} tin nhưng không ghi được vào tab sent_log. Hãy kiểm "
            f"tra tài khoản của bot còn quyền Editor trên Google Sheet không.\n\n{log_error!r}"
        )
    return list(dict.fromkeys(problems))


def _warn_once(text: str) -> None:
    """Báo vấn đề cho người quản lý bot qua Telegram, mỗi vấn đề tối đa 1 lần/ngày."""
    key = ("warning", text)
    if DRY_RUN or ledger.has(key):
        return
    try:
        send_warning(f"⚠️ <b>Bot cần bạn kiểm tra</b>\n\n{html.escape(text[:1000])}")
    except Exception as exc:
        if not getattr(exc, "delivered", 0):
            print(f"[WARN] Không gửi được cảnh báo qua Telegram: {exc!r}")
            return
    ledger.add(key)


if __name__ == "__main__":
    main()
