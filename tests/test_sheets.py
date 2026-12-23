"""Tests for sheets.load_sent_log — header validation & dedup key parsing.

Không gọi Google API: _get_client được mock để trả worksheet giả.
"""

import json
from unittest.mock import MagicMock, patch

import pytest
import requests
from gspread.exceptions import APIError

from src import sheets

HEADER = ["date_sent", "customer_name", "event_type", "notify_type", "year"]


@pytest.fixture(autouse=True)
def _forget_opened_tabs():
    sheets._open_tab.cache_clear()
    yield
    sheets._open_tab.cache_clear()


def _fake_ws(values, records):
    ws = MagicMock()
    ws.get_all_values.return_value = values
    ws.get_all_records.return_value = records
    client = MagicMock()
    client.open_by_key.return_value.worksheet.return_value = ws
    return client


# Dùng patch.object trên chính object module `sheets` (không dùng chuỗi
# "src.sheets._get_client") để không bị lệ thuộc trạng thái sys.modules mà
# test_main.py thao túng (purge/re-import) — nếu không sẽ gọi mạng thật.


def test_load_sent_log_parses_keys():
    values = [HEADER, ["2026-07-14", "Lan", "birthday", "T-0", "2026"]]
    records = [{"date_sent": "2026-07-14", "customer_name": "Lan",
                "event_type": "birthday", "notify_type": "T-0", "year": "2026"}]
    with patch.object(sheets, "_get_client", return_value=_fake_ws(values, records)):
        result = sheets.load_sent_log()
    assert result == {("Lan", "birthday", "T-0", "2026")}


def test_load_sent_log_empty_sheet_returns_empty_set():
    with patch.object(sheets, "_get_client", return_value=_fake_ws([], [])):
        assert sheets.load_sent_log() == set()


def test_load_sent_log_raises_when_header_missing():
    """Header bị xoá → dòng dữ liệu đầu bị hiểu nhầm là header → phải BÁO LỖI,
    không được lặng lẽ trả rỗng (sẽ gây gửi lặp)."""
    # Không có dòng header; dòng đầu là dữ liệu thật.
    values = [["2026-07-14", "Lan", "birthday", "T-0", "2026"],
              ["2026-07-14", "Hoa", "birthday", "T-0", "2026"]]
    with patch.object(sheets, "_get_client", return_value=_fake_ws(values, [])):
        with pytest.raises(ValueError, match="sent_log"):
            sheets.load_sent_log()


def test_load_sent_log_tolerates_header_whitespace_and_extra_cols():
    values = [["date_sent", " customer_name ", "event_type", "notify_type", "year", "note"]]
    records = []
    with patch.object(sheets, "_get_client", return_value=_fake_ws(values, records)):
        assert sheets.load_sent_log() == set()


# ---------------------------------------------------------------------------
# append_sent_rows: được gọi sau TỪNG tin nên phải nhẹ và chịu được lỗi tạm thời
# ---------------------------------------------------------------------------

def _row(name):
    return {"date_sent": "2026-12-24", "customer_name": name,
            "event_type": "birthday", "notify_type": "T-0", "year": 2026}


def _api_error(status):
    response = requests.Response()
    response.status_code = status
    response._content = json.dumps({"error": {"code": status, "message": "x", "status": "x"}}).encode()
    return APIError(response)


def test_append_opens_sheet_once_and_writes_rows_in_one_request():
    client = _fake_ws([], [])
    with patch.object(sheets, "_get_client", return_value=client) as get_client:
        sheets.append_sent_rows([_row("Lan"), _row("Hoa")])
        sheets.append_sent_rows([_row("Mai")])
    assert get_client.call_count == 1
    append_rows = client.open_by_key.return_value.worksheet.return_value.append_rows
    assert [call.args[0] for call in append_rows.call_args_list] == [
        [["2026-12-24", "Lan", "birthday", "T-0", "2026"], ["2026-12-24", "Hoa", "birthday", "T-0", "2026"]],
        [["2026-12-24", "Mai", "birthday", "T-0", "2026"]],
    ]


@pytest.mark.parametrize("status, attempts", [(503, 2), (429, 2), (403, 1)])
def test_append_retries_only_temporary_errors(status, attempts):
    client = _fake_ws([], [])
    append_rows = client.open_by_key.return_value.worksheet.return_value.append_rows
    append_rows.side_effect = [_api_error(status), None]
    with patch.object(sheets, "_get_client", return_value=client):
        if status == 403:
            with pytest.raises(APIError):
                sheets.append_sent_rows([_row("Lan")])
        else:
            sheets.append_sent_rows([_row("Lan")])
    assert append_rows.call_count == attempts
