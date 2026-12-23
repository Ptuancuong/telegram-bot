"""Tests for ledger.py — sổ gửi trong ngày (lớp chống gửi lặp thứ hai)."""

from datetime import date

import pytest

from src import ledger

KEY = ("Trần Thị B", "birthday", "T-0", "2026")


@pytest.fixture
def book(monkeypatch, tmp_path):
    path = tmp_path / "ledger.txt"
    monkeypatch.setattr(ledger, "LEDGER_FILE", str(path))
    monkeypatch.setattr(ledger, "TELEGRAM_BOT_TOKEN", "secret-token")
    monkeypatch.setattr(ledger, "today_vn", lambda: date(2026, 12, 24))
    return path


def test_remembers_added_keys(book):
    assert not ledger.has(KEY)
    ledger.add(KEY)
    ledger.add(("Khách khác", *KEY[1:]))
    assert ledger.has(KEY)
    assert not ledger.has((KEY[0], "birthday", "T-1", "2026"))


def test_file_contains_no_customer_name_or_token(book):
    ledger.add(KEY)
    content = book.read_text(encoding="utf-8")
    assert "Trần" not in content and "secret-token" not in content


def test_forgets_previous_day(book, monkeypatch):
    ledger.add(KEY)
    monkeypatch.setattr(ledger, "today_vn", lambda: date(2026, 12, 25))
    assert not ledger.has(KEY)
    ledger.add(("Khách khác", *KEY[1:]))
    assert len(book.read_text(encoding="utf-8").split()) == 2  # ngày + 1 mã, sổ không phình ra


@pytest.mark.parametrize("content", ["", "\n", "rác không đúng định dạng"])
def test_damaged_file_counts_as_empty(book, content):
    book.write_text(content, encoding="utf-8")
    assert not ledger.has(KEY)
    ledger.add(KEY)
    assert ledger.has(KEY)


def test_disabled_without_file(monkeypatch, tmp_path):
    monkeypatch.setattr(ledger, "LEDGER_FILE", "")
    monkeypatch.chdir(tmp_path)
    ledger.add(KEY)
    assert not ledger.has(KEY)
    assert list(tmp_path.iterdir()) == []
