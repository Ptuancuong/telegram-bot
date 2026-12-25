"""Tests for gemini.py — Phase 2 wish generation.

Không gọi mạng thật: `requests.post` được mock. Kiểm:
  - Tắt cờ / thiếu key  -> None (fallback template)
  - Thành công          -> list câu chúc (parse theo ===)
  - HTTP/mạng lỗi       -> None (nuốt exception)
  - Output rỗng/lạ      -> None
  - build_message dùng câu AI khi có, và fallback khi None
  - Prompt chứa xưng hô + tên + dịp đúng
"""

from unittest.mock import MagicMock, patch

import pytest

from src import config, gemini
from src.events import Event
from src.messages import build_message


def _event(name="Lan", event_type="birthday", notify_type="T-0", year=2025,
           gender="Nữ", note=""):
    return Event(
        customer={"name": name, "gender": gender, "birth_date": "15/06/1990", "note": note},
        event_type=event_type,
        notify_type=notify_type,
        year=year,
    )


@pytest.fixture
def ai_on(monkeypatch):
    """Bật AI + key giả cho các test cần gọi Gemini.

    Ghi đè fixture autouse `_disable_ai_by_default` trong conftest.py (pytest chạy
    fixture autouse cùng scope trước fixture được yêu cầu tường minh).
    """
    monkeypatch.setattr(config, "USE_AI", True)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "GEMINI_MODEL", "gemini-3.1-flash-lite")


def _mock_response(text):
    resp = MagicMock()
    resp.raise_for_status.return_value = None
    resp.json.return_value = {
        "candidates": [{"content": {"parts": [{"text": text}]}}]
    }
    return resp


# ---------------------------------------------------------------------------
# Gate: tắt AI / thiếu key -> None (không gọi mạng)
# ---------------------------------------------------------------------------

def test_returns_none_when_ai_disabled(monkeypatch):
    monkeypatch.setattr(config, "USE_AI", False)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    with patch("src.gemini.requests.post") as post:
        assert gemini.generate_wishes(_event(), ("em", "anh")) is None
        post.assert_not_called()


def test_returns_none_when_key_missing(monkeypatch):
    monkeypatch.setattr(config, "USE_AI", True)
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    with patch("src.gemini.requests.post") as post:
        assert gemini.generate_wishes(_event(), ("em", "anh")) is None
        post.assert_not_called()


# ---------------------------------------------------------------------------
# Thành công: parse theo === , tối đa 3 câu
# ---------------------------------------------------------------------------

def test_parses_three_wishes(ai_on):
    text = "Chúc em Lan sinh nhật vui!\n===\nHappy birthday em Lan 🎂\n===\nMừng sinh nhật em nha 🎉"
    with patch("src.gemini.requests.post", return_value=_mock_response(text)):
        wishes = gemini.generate_wishes(_event(), ("em", "anh"))
    assert wishes == [
        "Chúc em Lan sinh nhật vui!",
        "Happy birthday em Lan 🎂",
        "Mừng sinh nhật em nha 🎉",
    ]


def test_caps_at_three(ai_on):
    text = "\n===\n".join(f"Câu {i}" for i in range(6))
    with patch("src.gemini.requests.post", return_value=_mock_response(text)):
        wishes = gemini.generate_wishes(_event(), ("em", "anh"))
    assert len(wishes) == 3


def test_fallback_split_on_blank_lines(ai_on):
    """Nếu model không dùng === thì tách theo dòng trống."""
    text = "Lời chúc một.\n\nLời chúc hai.\n\nLời chúc ba."
    with patch("src.gemini.requests.post", return_value=_mock_response(text)):
        wishes = gemini.generate_wishes(_event(), ("em", "anh"))
    assert wishes == ["Lời chúc một.", "Lời chúc hai.", "Lời chúc ba."]


def test_strips_numbering_and_bullets(ai_on):
    text = "1. Chúc mừng\n===\n- Vui vẻ nhé\n===\n• Mạnh khoẻ"
    with patch("src.gemini.requests.post", return_value=_mock_response(text)):
        wishes = gemini.generate_wishes(_event(), ("em", "anh"))
    assert wishes == ["Chúc mừng", "Vui vẻ nhé", "Mạnh khoẻ"]


# ---------------------------------------------------------------------------
# Lỗi -> None (nuốt exception)
# ---------------------------------------------------------------------------

def test_network_error_returns_none(ai_on):
    with patch("src.gemini.requests.post", side_effect=RuntimeError("boom")):
        assert gemini.generate_wishes(_event(), ("em", "anh")) is None


def test_http_error_returns_none(ai_on):
    resp = MagicMock()
    resp.raise_for_status.side_effect = RuntimeError("429 quota")
    with patch("src.gemini.requests.post", return_value=resp):
        assert gemini.generate_wishes(_event(), ("em", "anh")) is None


def test_bad_json_shape_returns_none(ai_on):
    resp = MagicMock()
    resp.raise_for_status.return_value = None
    resp.json.return_value = {"unexpected": "shape"}
    with patch("src.gemini.requests.post", return_value=resp):
        assert gemini.generate_wishes(_event(), ("em", "anh")) is None


def test_empty_output_returns_none(ai_on):
    with patch("src.gemini.requests.post", return_value=_mock_response("   \n  \n")):
        assert gemini.generate_wishes(_event(), ("em", "anh")) is None


# ---------------------------------------------------------------------------
# Prompt nội dung
# ---------------------------------------------------------------------------

def test_prompt_contains_salutation_name_and_occasion(ai_on):
    captured = {}

    def _capture(url, headers=None, json=None, timeout=None):
        captured["prompt"] = json["contents"][0]["parts"][0]["text"]
        return _mock_response("A\n===\nB")

    with patch("src.gemini.requests.post", side_effect=_capture):
        gemini.generate_wishes(_event(name="Hùng"), ("anh", "em"))

    p = captured["prompt"]
    assert "Hùng" in p
    assert '"anh"' in p and '"em"' in p
    assert "sinh nhật" in p


def test_prompt_tet_am_includes_lunar_year(ai_on):
    captured = {}

    def _capture(url, headers=None, json=None, timeout=None):
        captured["prompt"] = json["contents"][0]["parts"][0]["text"]
        return _mock_response("A\n===\nB")

    with patch("src.gemini.requests.post", side_effect=_capture):
        gemini.generate_wishes(_event(event_type="tet_am", year=2025), ("em", "anh"))

    assert "Ất Tỵ" in captured["prompt"]


def test_request_uses_configured_model_and_key(ai_on):
    captured = {}

    def _capture(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        return _mock_response("A\n===\nB")

    with patch("src.gemini.requests.post", side_effect=_capture):
        gemini.generate_wishes(_event(), ("em", "anh"))

    assert "gemini-3.1-flash-lite:generateContent" in captured["url"]
    # Key đi qua header, không lọt vào URL (tránh rò rỉ qua chuỗi lỗi HTTP).
    assert captured["headers"] == {"x-goog-api-key": "test-key"}
    assert "test-key" not in captured["url"]


# ---------------------------------------------------------------------------
# build_message tích hợp: dùng AI khi có, fallback khi None
# ---------------------------------------------------------------------------

def test_build_message_uses_ai_wishes(ai_on):
    text = "Chúc em Lan sinh nhật vui 🎂\n===\nHappy birthday em nha 🎉"
    with patch("src.gemini.requests.post", return_value=_mock_response(text)):
        msg = build_message(_event(name="Lan"), ("em", "anh"))
    assert "Chúc em Lan sinh nhật vui" in msg
    assert "<pre>" in msg
    # Header vẫn có tên + nhãn dịp
    assert "Lan" in msg and "Sinh nhật" in msg


def test_build_message_falls_back_to_template_on_error(ai_on):
    with patch("src.gemini.requests.post", side_effect=RuntimeError("boom")):
        msg = build_message(_event(name="Lan"), ("em", "anh"))
    # Vẫn có 2–3 khối <pre> từ template, không rỗng
    import re
    blocks = re.findall(r"<pre>.*?</pre>", msg, re.DOTALL)
    assert 2 <= len(blocks) <= 3


def test_build_message_escapes_ai_html(ai_on):
    """Câu chúc AI chứa ký tự HTML phải được escape trong <pre>."""
    text = "Chúc <b>em</b> & bạn 🎂\n===\nVui nhé"
    with patch("src.gemini.requests.post", return_value=_mock_response(text)):
        msg = build_message(_event(), ("em", "anh"))
    assert "&lt;b&gt;" in msg and "&amp;" in msg
    assert "<b>em</b> &" not in msg


# ---------------------------------------------------------------------------
# Nhiều khách cùng lúc (ngày Tết): gộp lượt gọi
# ---------------------------------------------------------------------------

NAMES = ["NGUYEN VAN HUNG", "Trần Thị Đào", "Lê Minh", "Phạm Tú", "Vũ Hà", "Đỗ An", "Bùi Sơn"]


def _items(count=len(NAMES)):
    return [(_event(name=NAMES[i % len(NAMES)], event_type="tet_duong", year=2027), ("anh", "em"))
            for i in range(count)]


def _batch_reply(prompt, name_of=lambda name: name.split()[-1]):
    """Trả lời giả đúng định dạng yêu cầu, dựa theo danh sách khách trong prompt."""
    import re
    customers = re.findall(r"^\[(\d+)\] Tên: (.*?);", prompt, re.M)
    return "\n".join(
        f"[{n}]\n" + "\n===\n".join(f"Chúc anh {name_of(name)} câu {k}" for k in (1, 2, 3))
        for n, name in customers
    )


def _post_replying(make_text):
    def post(url, headers=None, json=None, timeout=None):
        return _mock_response(make_text(json["contents"][0]["parts"][0]["text"]))
    return MagicMock(side_effect=post)


def test_few_customers_use_one_call_each(ai_on):
    with patch("src.gemini.requests.post", _post_replying(lambda p: "A\n===\nB")) as post:
        assert gemini.generate_wishes_many(_items(5)) == [["A", "B"]] * 5
    assert post.call_count == 5


def test_tet_batches_67_customers_into_7_calls(ai_on):
    with patch("src.gemini.requests.post", _post_replying(_batch_reply)) as post:
        wishes = gemini.generate_wishes_many(_items(67))
    assert post.call_count == 7
    assert len(wishes) == 67
    for (event, _), w in zip(_items(67), wishes):
        assert len(w) == 3 and all(event.customer["name"].split()[-1] in x for x in w)


def test_batch_matches_names_without_accents(ai_on):
    """Sheet ghi HOA không dấu, Gemini viết có dấu: vẫn nhận là đúng khách."""
    accents = {"HUNG": "Hùng", "Đào": "đào"}
    reply = lambda p: _batch_reply(p, lambda n: accents.get(n.split()[-1], n.split()[-1]))
    with patch("src.gemini.requests.post", _post_replying(reply)):
        wishes = gemini.generate_wishes_many(_items())
    assert "Hùng" in wishes[0][0] and "đào" in wishes[1][0]


def test_batch_tolerates_markdown_numbers(ai_on):
    reply = lambda p: _batch_reply(p).replace("[1]", "**[1]**").replace("[2]", "### [2]:")
    with patch("src.gemini.requests.post", _post_replying(reply)):
        wishes = gemini.generate_wishes_many(_items())
    assert wishes[0][0] == "Chúc anh HUNG câu 1" and wishes[1][0] == "Chúc anh Đào câu 1"


def test_batch_drops_wishes_meant_for_someone_else(ai_on):
    """Model đánh lệch số khách → thà dùng template còn hơn chúc nhầm tên."""
    def shifted(prompt):
        return _batch_reply(prompt).replace("[1]", "[x]").replace("[2]", "[1]").replace("[x]", "[2]")
    with patch("src.gemini.requests.post", _post_replying(shifted)):
        wishes = gemini.generate_wishes_many(_items())
    assert wishes[0] is None and wishes[1] is None
    assert len(wishes[2]) == 3


def test_batch_name_check_uses_whole_words(ai_on):
    """'Hà' không được coi là có mặt chỉ vì câu có chữ 'khách hàng'."""
    reply = lambda p: _batch_reply(p, lambda n: "khách hàng" if n == "Vũ Hà" else n.split()[-1])
    with patch("src.gemini.requests.post", _post_replying(reply)):
        wishes = gemini.generate_wishes_many(_items())
    assert wishes[NAMES.index("Vũ Hà")] is None


@pytest.mark.parametrize("name, cal, wish, kept", [
    ("Bùi Đình Phong", "anh", "Chúc anh Phong năm mới an khang", True),
    ("Bùi Đình Phong", "anh", "Kính chúc anh Bùi Đình Phong an khang", True),
    ("BUI DINH PHONG", "anh", "Chúc anh Đình Phong an khang", True),
    ("Bùi Đình Phong", "anh", "Chúc mừng năm mới em Đình Phong", False),  # Gemini thật đã viết vậy
    ("Bùi Đình Phong", "anh", "Chúc Đình Phong năm mới an khang, anh nhé", False),
    # Tên trùng với từ xưng hô
    ("Nguyễn Mai Anh", "anh", "Chúc Mai Anh năm mới an khang", False),
    ("Phạm Anh Tuấn", "anh", "Chúc anh Tuấn năm mới an khang", True),
    ("Đỗ Thùy Chi", "chị", "Chúc Thùy Chi năm mới an khang", False),
    ("Hoàng Thị Em", "chị", "Chúc chị Em năm mới an khang", True),
    ("", "anh", "Chúc anh năm mới an khang", False),
])
def test_batch_keeps_only_wishes_that_address_customer_correctly(ai_on, name, cal, wish, kept):
    items = _items(6) + [(_event(name=name, event_type="tet_duong", year=2027), (cal, "em"))]
    others = lambda p: _batch_reply(p.split("\n[7]")[0])
    reply = lambda p: others(p) + "\n[7]\n" + "\n===\n".join([wish] * 3)
    with patch("src.gemini.requests.post", _post_replying(reply)):
        wishes = gemini.generate_wishes_many(items)
    assert wishes[6] == ([wish] * 3 if kept else None)
    assert all(wishes[:6])


def test_batch_customer_missing_from_reply_is_none(ai_on):
    with patch("src.gemini.requests.post", _post_replying(lambda p: _batch_reply(p).split("[7]")[0])):
        wishes = gemini.generate_wishes_many(_items())
    assert wishes[6] is None and all(wishes[:6])


def test_batch_stops_calling_after_gemini_keeps_failing(ai_on):
    """Gemini hỏng hẳn: thử lại lượt đầu rồi thôi, không ngồi chờ cả 7 lượt."""
    import requests
    with patch("src.gemini.requests.post", side_effect=requests.ReadTimeout()) as post:
        assert gemini.generate_wishes_many(_items(67)) == [None] * 67
    assert post.call_count == 3


def test_batch_not_called_when_ai_disabled():
    with patch("src.gemini.requests.post") as post:
        assert gemini.generate_wishes_many(_items(67)) == [None] * 67
    post.assert_not_called()


def test_batch_prompt_has_each_customer_details(ai_on):
    items = _items(6)
    items[1] = (_event(name="Trần Thị\nĐào", event_type="birthday"), ("cô", "cháu"))
    prompt = gemini._build_batch_prompt(items)
    assert '[1] Tên: NGUYEN VAN HUNG; giới tính: Nữ; dịp: Tết Dương lịch (Tết Tây, ngày 1/1), năm mới 2027' in prompt
    assert 'dịp: sinh nhật; gọi khách là "cô", mình tự xưng là "cháu"' in prompt
    assert "[2] Tên: Trần Thị Đào;" in prompt  # tên không được xuống dòng, kẻo lẫn với khách khác


def test_note_is_never_sent_to_gemini(ai_on):
    """Lời chúc chỉ chúc chung: ghi chú riêng về khách không được tới Gemini."""
    item = (_event(name="Hà", note="mới mở quán cà phê"), ("chị", "em"))
    for prompt in (gemini._build_prompt(*item), gemini._build_batch_prompt([item] * 6)):
        assert "Hà" in prompt and "cà phê" not in prompt
        assert "KHÔNG đi sâu vào chuyện riêng" in prompt


def test_single_call_retries_temporary_error(ai_on):
    import requests
    ok = _mock_response("A\n===\nB")
    with patch("src.gemini.requests.post", side_effect=[requests.ReadTimeout(), ok]):
        assert gemini.generate_wishes(_event(), ("em", "anh")) == ["A", "B"]
