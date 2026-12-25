"""Chống gửi lặp: chạy main() nhiều lần như các lần chạy trong cùng một ngày.

Google Sheet và Telegram được thay bằng bản giả CÓ NHỚ trạng thái, nên test kiểm
đúng điều người dùng thấy: mỗi tin tới đúng 1 lần, kể cả khi có lần chạy hỏng.
"""

import re
from collections import Counter
from datetime import date, timedelta

import pytest

TET = date(2027, 1, 1)
ORDINARY_DAY = date(2026, 11, 19)


class World:
    def __init__(self, main):
        self.main = main
        self.today = ORDINARY_DAY
        self.customers = [_customer("Khach 01", "19/11/1980")]
        self.rows = []           # tab sent_log
        self.sheet_errors = []   # lỗi cho các lượt ghi kế tiếp; ALWAYS = hỏng luôn
        self.inbox = []          # tin đã tới Telegram
        self.rings = []          # các tin trong đó có kêu chuông
        self.send_errors = {}    # {lượt gửi thứ n trong 1 lần chạy: lỗi}

    def run(self) -> int:
        """Một lần chạy bot. Trả về exit code."""
        self.attempts = 0
        try:
            self.main.main()
        except SystemExit as exc:
            return exc.code
        return 0

    def send(self, text, silent=False):
        self.attempts += 1
        error = self.send_errors.get(self.attempts)
        if error is None or getattr(error, "delivered", 0):
            self.inbox.append(text)
            if not silent:
                self.rings.append(text)
        if error is not None:
            raise error

    def append(self, rows):
        if self.sheet_errors:
            error = self.sheet_errors[0]
            if error is not ALWAYS:
                self.sheet_errors.pop(0)
            raise PermissionError("[403]: The caller does not have permission")
        self.rows += rows

    def sent_log(self):
        return {(r["customer_name"], r["event_type"], r["notify_type"], str(r["year"])) for r in self.rows}

    @property
    def deliveries(self) -> Counter:
        """Số lần mỗi khách được nhắc."""
        return Counter(m.group() for t in self.inbox if (m := re.search(r"Khach \d\d", t)))

    @property
    def warnings(self) -> list:
        return [t for t in self.inbox if "⚠️" in t]


ALWAYS = object()


def _customer(name, birth_date="05/05/1980"):
    return {"name": name, "gender": "Nam", "birth_date": birth_date, "active": "TRUE"}


def _sixty_seven():
    return [_customer(f"Khach {i:02d}") for i in range(1, 68)]


@pytest.fixture
def world(monkeypatch, tmp_path):
    import src.main as main

    w = World(main)
    monkeypatch.setattr(main, "DRY_RUN", False)
    monkeypatch.setattr(main, "load_customers", lambda: w.customers)
    monkeypatch.setattr(main, "load_sent_log", w.sent_log)
    monkeypatch.setattr(main, "append_sent_rows", w.append)
    monkeypatch.setattr(main, "send_message", w.send)
    monkeypatch.setattr(main, "send_warning", w.send)
    monkeypatch.setattr(main.ledger, "LEDGER_FILE", str(tmp_path / "ledger.txt"))
    # Đóng băng ngày trong chính các module mà main đang dùng.
    monkeypatch.setattr(main, "today_vn", lambda: w.today)
    monkeypatch.setattr(main.ledger, "today_vn", lambda: w.today)
    monkeypatch.setitem(main.scan_events.__globals__, "today_vn", lambda: w.today)
    monkeypatch.setitem(main.scan_events.__globals__, "tomorrow_vn", lambda: w.today + timedelta(days=1))
    monkeypatch.setitem(main.get_salutation.__globals__, "today_vn", lambda: w.today)
    return w


def test_normal_day_sends_once_across_many_runs(world):
    assert [world.run() for _ in range(5)] == [0] * 5
    assert world.deliveries == {"Khach 01": 1}
    assert len(world.rows) == 1
    assert world.warnings == []


def test_sheet_not_writable_still_sends_once(world):
    """Sự cố thật 19–28/11/2026: Sheet đọc được nhưng không ghi được, 4 lần chạy/ngày."""
    world.sheet_errors = [ALWAYS]

    codes = [world.run() for _ in range(4)]

    assert world.deliveries == {"Khach 01": 1}
    assert len(world.warnings) == 1
    assert "quyền Editor" in world.warnings[0]
    assert codes[0] == 1  # GitHub Actions báo đỏ


def test_sheet_not_writable_on_tet_sends_each_customer_once(world):
    world.today, world.customers = TET, _sixty_seven()
    world.sheet_errors = [ALWAYS]
    for _ in range(4):
        world.run()
    assert world.deliveries == {c["name"]: 1 for c in world.customers}
    assert len(world.warnings) == 1


def test_killed_midway_only_sends_the_rest(world):
    """Hết giờ chạy / bị ngắt ở tin 31 của 67: lần sau gửi nốt 37 tin, không gửi lại 30 tin đầu."""
    world.today, world.customers = TET, _sixty_seven()
    world.send_errors = {31: KeyboardInterrupt()}
    with pytest.raises(KeyboardInterrupt):
        world.run()
    assert len(world.inbox) == len(world.rows) == 30

    world.send_errors = {}
    assert world.run() == 0
    assert world.deliveries == {c["name"]: 1 for c in world.customers}
    assert len(world.rows) == 67


def test_killed_midway_without_ledger_relies_on_sent_log(world, monkeypatch):
    """sent_log được ghi sau TỪNG tin, nên mất cả sổ dự phòng cũng không gửi lặp."""
    monkeypatch.setattr(world.main.ledger, "LEDGER_FILE", "")
    test_killed_midway_only_sends_the_rest(world)


def test_one_failed_message_does_not_block_the_others(world):
    world.customers = [_customer(f"Khach {i:02d}", "19/11/1980") for i in range(1, 6)]
    world.send_errors = {3: world.main.DeliveryError("Telegram lỗi", delivered=0)}
    assert world.run() == 1
    assert "Khach 03" not in world.deliveries and len(world.rows) == 4

    world.send_errors = {}
    assert world.run() == 0
    assert world.deliveries == {c["name"]: 1 for c in world.customers}


def test_message_that_reached_one_recipient_is_not_resent(world):
    """2 người nhận, 1 người chặn bot: người còn lại không bị nhận lặp."""
    world.send_errors = {1: world.main.DeliveryError("người nhận …9999 lỗi", delivered=1)}
    assert world.run() == 1
    world.send_errors = {}
    assert world.run() == 0
    assert world.deliveries == {"Khach 01": 1}
    assert len(world.rows) == 1
    assert "…9999" in world.warnings[0]


def test_employee_gets_wishes_but_no_warnings(world, monkeypatch):
    """Bot lỗi đúng ngày có sinh nhật: nhân viên vẫn nhận lời chúc, chỉ người quản lý nhận cảnh báo."""
    import src.telegram as telegram

    chats = {"nhan-vien": [], "quan-ly": []}
    monkeypatch.setattr(telegram, "DRY_RUN", False)
    monkeypatch.setattr(telegram, "TELEGRAM_BOT_TOKEN", "fake")
    monkeypatch.setattr(telegram, "TELEGRAM_CHAT_IDS", list(chats))
    monkeypatch.setattr(telegram, "TELEGRAM_ADMIN_CHAT_ID", "quan-ly")
    monkeypatch.setattr(telegram, "_post", lambda chat_id, text, silent: chats[chat_id].append(text))
    monkeypatch.setattr(world.main, "send_message", telegram.send_message)
    monkeypatch.setattr(world.main, "send_warning", telegram.send_warning)

    world.sheet_errors = [ALWAYS]
    for _ in range(3):
        world.run()

    wish, warning = chats["quan-ly"]
    assert chats["nhan-vien"] == [wish]
    assert "Khach 01" in wish and "⚠️" in warning


def test_temporary_sheet_error_is_caught_up(world):
    """Ghi log lỗi 1 lượt rồi ổn lại: dòng thiếu được ghi bù, không thiếu không thừa."""
    world.customers = [_customer(f"Khach {i:02d}", "19/11/1980") for i in range(1, 4)]
    world.sheet_errors = [PermissionError()]
    assert world.run() == 0
    assert sorted(r["customer_name"] for r in world.rows) == ["Khach 01", "Khach 02", "Khach 03"]
    assert world.warnings == []


def test_unreadable_sheet_warns_once_a_day(world, monkeypatch):
    def broken():
        raise RuntimeError("Sheet <hỏng>")

    monkeypatch.setattr(world.main, "load_customers", broken)
    for _ in range(3):
        with pytest.raises(RuntimeError):
            world.run()
    assert len(world.inbox) == 1
    assert "Sheet &lt;hỏng&gt;" in world.inbox[0]  # đã escape HTML


def test_tet_messages_are_numbered_and_only_first_rings(world):
    world.today, world.customers = TET, _sixty_seven()
    world.run()
    assert [t.split(" · ")[0] for t in world.inbox] == [f"<b>{n}/67</b>" for n in range(1, 68)]
    assert world.rings == world.inbox[:1]


def test_warning_rings_even_after_silent_messages(world):
    world.today, world.customers = TET, _sixty_seven()
    world.sheet_errors = [ALWAYS]
    world.run()
    assert world.rings == [world.inbox[0], *world.warnings] and len(world.warnings) == 1


def test_pauses_between_messages(world, sleeps):
    world.customers = [_customer(f"Khach {i:02d}", "19/11/1980") for i in range(1, 5)]
    world.run()
    assert sleeps == [1, 1, 1]


def test_run_log_has_no_customer_names(world, capsys):
    """Repo công khai → log Actions công khai → không được in tên khách."""
    world.sheet_errors = [ALWAYS]
    world.run()
    out = capsys.readouterr().out
    assert "Sent 1/1" in out
    assert "Khach" not in out
