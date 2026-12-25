# CLAUDE.md

Hướng dẫn cho Claude Code khi làm việc trong dự án này.

## Dự án là gì

Customer care bot đơn giản: mỗi sáng 8h (giờ VN), quét Google Sheet khách hàng,
phát hiện ai có **sinh nhật / Tết Tây / Tết Âm** rơi vào **hôm nay (T-0)** hoặc
**ngày mai (T-1)**, rồi gửi về **Telegram** của người phụ trách. Có chống gửi
trùng. Chạy trên **GitHub Actions**, do **Google Apps Script** gọi lúc 8h.

Hai loại tin theo `notify_type` (xử lý ở `messages.build_message`):

- **T-1 (báo trước 1 ngày)** — tin **nhắc ngắn**, **không** gọi Gemini, **không**
  kèm khối lời chúc (xem `messages._reminder_message`):
  - **Sinh nhật**: nhắc **riêng từng khách** (kèm tên + SĐT) — "Ngày mai là sinh
    nhật anh Nguyễn Văn A. Nhớ chuẩn bị lời chúc…".
  - **Tết dương/âm**: **1 tin nhắc CHUNG** cho toàn bộ khách (không theo từng
    người) — "Ngày mai là Tết Dương lịch (2026). Nhớ gửi lời chúc cho toàn bộ
    khách hàng nhé!". Tin gộp này do `events.scan_events` phát **một** Event với
    `customer.name = AGGREGATE_CUSTOMER` (`"(tất cả khách)"`); dedup dùng chính
    tên giả đó làm `customer_name` trong `sent_log`.
- **T-0 (đúng ngày)**: mỗi khách 1 tin kèm **2–3 lời chúc** soạn sẵn (trong
  `<pre>` để chạm-copy, dán sang Zalo gửi khách) — cả sinh nhật lẫn Tết.

**Persona/văn phong lời chúc**: nhân viên ngân hàng chăm sóc khách mình phụ
trách — lịch sự, chân thành, đủ nghiêm túc mà không cứng nhắc, KHÔNG sến súa,
hạn chế emoji (≤1/câu). Áp dụng cho cả prompt Gemini (`gemini.py`) lẫn template
fallback (`messages.py`). **Chỉ chúc chung** (sức khỏe, bình an, công việc thuận
lợi…), không đi sâu chuyện riêng như kinh doanh, con cháu, sở thích; vì vậy cột
`note` không được đưa vào prompt (người dùng chốt 25/12/2026).

**Nhiều tin trong một lần chạy**: đánh số `12/67` ở đầu tin (`build_messages`), chỉ
tin đầu kêu chuông (`send_message(silent=True)` cho các tin sau).

Nguồn yêu cầu gốc: `Workflow_tạo_customer_care_bot_đơn_giản.docx`.

## Trạng thái: Phase 2 HOÀN TẤT

- **Phase 1 (XONG)**: template lời chúc cố định, verify end-to-end trên production.
- **Phase 2 (XONG)**: Gemini sinh lời chúc, template làm fallback.
  - Toàn bộ logic AI ở `src/gemini.py` (REST + `requests`, không SDK ngoài).
    `generate_wishes()` trả `None` ở mọi lỗi (tắt cờ, thiếu key, network, quota,
    output rỗng) → `messages.build_messages` rơi về template. Bot không im lặng.
  - Trên 5 tin T-0 (ngày Tết là cả danh sách khách): `generate_wishes_many()` gộp 10
    khách/lượt gọi, tách kết quả theo số `[1]`, `[2]`…, chỉ giữ câu gọi khách đúng
    kiểu "chị Hà" (Gemini thật có lúc gọi nhầm "anh" thành "em", hoặc gọi trống tên).
    Từ 5 tin trở xuống vẫn gọi lẻ bằng prompt đã chốt.
  - `messages.py`: `build_messages` ưu tiên AI rồi fallback; tách `_template_wishes`
    (Phase 1) + `_wrap_telegram` (đóng khung + escape HTML dùng chung).
  - Cấu hình mới ở `config.py`: `GEMINI_API_KEY`, `GEMINI_MODEL`
    (mặc định `gemini-3.1-flash-lite`), `USE_AI` (mặc định bật).
  - Model mặc định cũ `gemini-2.5-flash` bị chặn với user mới → dùng
    **`gemini-3.1-flash-lite`** (rẻ/nhanh, tiếng Việt tốt).
  - Ranh giới giữ nguyên: đừng trộn logic AI vào module khác ngoài `gemini.py`.
  - Bảo mật: key đi qua header `x-goog-api-key` (không để trong URL) tránh lộ
    qua chuỗi lỗi HTTP in ra log Actions.
  - **Verify end-to-end trên production (2026-07-14)**: chạy GitHub Actions
    (workflow_dispatch) → Gemini sinh lời chúc → gửi Telegram thật, người dùng
    xác nhận nhận được tin. Văn phong "nhân viên ngân hàng" đã chốt.
  - Phase 3 (nếu có sau này) chưa định nghĩa — chỉ làm khi người dùng yêu cầu rõ.

## Tech stack

Python 3.11 · `gspread` + `google-auth` (Google Sheet) · `requests` (Telegram API) ·
`zoneinfo` + `tzdata` (giờ VN, **không dùng pytz**) · thuật toán âm lịch **tự viết**
(Hồ Ngọc Đức, UTC+7 — **không dùng thư viện âm lịch ngoài**) · GitHub Actions ·
Google Apps Script (hẹn giờ).

## Cấu trúc code

```
src/
  config.py      # đọc env + helper giờ VN: today_vn(), tomorrow_vn(); cờ DRY_RUN
  lunar.py       # thuật toán Hồ Ngọc Đức (tz=7); dùng nhất: tet_solar_date(year)
  sheets.py      # auth service account; load_customers(), load_sent_log(), append_sent_rows()
  events.py      # quét sự kiện T-1/T-0 + Tết toàn cục; lọc theo sent_log; trả list Event
  salutation.py  # (tuổi, giới tính) -> nhóm xưng hô (gọi khách / mình xưng)
  gemini.py      # sinh lời chúc: gọi lẻ hoặc gộp nhiều khách; lỗi -> None (template)
  messages.py    # template engine: chào + nội dung theo dịp + đuôi; random 2–3 biến thể
  telegram.py    # send_message: mọi người nhận; send_warning: người quản lý; lỗi -> DeliveryError(delivered=n)
  ledger.py      # sổ gửi trong ngày (GitHub cache), chống gửi lặp khi Sheet không ghi được
  retry.py       # call(fn): thử lại lỗi mạng/429/5xx, lỗi khác raise ngay
  main.py        # orchestrator: đọc -> quét -> render -> (gửi -> ghi log) từng tin
tests/
  test_lunar.py  # kiểm âm lịch vs ngày Tết đã biết
  test_events.py # T-1/T-0, biên 31/12, dedup
  test_no_resend.py # chạy main() nhiều lần/ngày với Sheet, Telegram giả có trạng thái
apps_script/daily_trigger.gs   # đồng hồ 8h: gọi workflow_dispatch của daily.yml
.github/workflows/daily.yml    # chạy bot; workflow_dispatch + workflow_call
.github/workflows/backup.yml   # lịch dự phòng của GitHub, chỉ chạy bot từ 8h trở đi
```

## Quy ước & ràng buộc

- **Múi giờ**: mọi mốc thời gian tính theo `Asia/Ho_Chi_Minh`. Không dùng
  `datetime.now()` trần — dùng `today_vn()` / `tomorrow_vn()` trong `config.py`.
- **Khoá chống trùng** (sent_log): `(name, event_type, notify_type, year)`.
  - `event_type` ∈ `birthday | tet_duong | tet_am`
  - `notify_type` ∈ `T-1 | T-0`
  - `year` = năm **dương lịch** của sự kiện.
  - Tin nhắc **Tết T-1 gộp** dùng `name = "(tất cả khách)"`
    (`events.AGGREGATE_CUSTOMER`) nên chỉ gửi 1 lần/năm/dịp.
- **Chống gửi lặp** (sự cố 19–28/11/2026: bot mất quyền ghi Sheet, mỗi tin gửi 4 lần):
  - Ghi `ledger` + `sent_log` **ngay sau từng tin**, không gom về cuối vòng lặp.
  - Đã có ít nhất 1 người nhận được thì coi là đã gửi. Chưa ai nhận thì không ghi, để
    lần chạy sau gửi lại.
  - Lỗi cần người dùng xử lý → `_warn_once` nhắn Telegram, mỗi vấn đề 1 lần/ngày.
- **Ai nhận tin gì** (người dùng chốt 25/12/2026): bot nối với 2 người, một là nhân viên
  đang dùng bot, một là người quản lý (người dùng, chỉ theo dõi chất lượng).
  - Tin nhắc và lời chúc thật → `send_message`, cả hai cùng nhận.
  - Cảnh báo lỗi → `send_warning`, chỉ `TELEGRAM_ADMIN_CHAT_ID` nhận.
  - Tin thử, tin mẫu: **không bao giờ gửi cho nhân viên**. Đưa nội dung cho người dùng
    xem trong khung chat; cần thử trên điện thoại thì job thử chỉ nạp
    `TELEGRAM_CHAT_ID: ${{ secrets.TELEGRAM_ADMIN_CHAT_ID }}`, không nạp danh sách thật.
- **Lịch chạy**: không thêm `schedule` vào `daily.yml`. Lịch GitHub trễ khoảng 7 giờ
  (dời mốc cũng không hết), và repo công khai 60 ngày không commit thì workflow có
  `schedule` bị tắt, kéo theo cả `workflow_dispatch`. Đừng viết step tự bật lại
  workflow: action làm việc này (`keepalive-workflow`) đã bị GitHub khoá vì vi phạm
  điều khoản.
- **birth_date**: định dạng `dd/mm/yyyy`, luôn đủ năm (chốt với người dùng). Tuổi =
  năm hiện tại − năm sinh.
- **Xưng hô** (theo tuổi): `<35` gọi "em" / mình xưng "anh"; `35–60` gọi
  "anh"(nam)/"chị"(nữ) / xưng "em"; `>60` gọi "chú"(nam)/"cô"(nữ) / xưng "cháu".
- **Tết Tây**: T-0 = 1/1, T-1 = 31/12. **Tết Âm**: convert mùng 1 âm → dương qua
  `tet_solar_date()`. Tết Tây/Âm áp dụng cho **mọi** khách `active`.
- **Bí mật**: không bao giờ commit `.env` / file credentials JSON. Khi cần demo
  dữ liệu, dùng giá trị giả. Repo và log Actions đều công khai: không in tên/SĐT khách
  ra log, không ghi tên khách thật vào tài liệu.

## Cấu trúc Google Sheet

- Tab `customers`: `name | gender | birth_date | age_group | note | active`
  (chỉ xử lý dòng `active` = TRUE). `note` chỉ để người dùng tự xem, bot không
  dùng. Cột **`phone`** (tuỳ chọn) nếu có sẽ hiện ở
  tiêu đề tin, bọc `<code>` cho chạm-copy. gspread map theo tên cột nên `phone`
  đặt ở đâu cũng được, miễn header đúng tên.
- Tab `sent_log`: `date_sent | customer_name | event_type | notify_type | year`.

## Biến môi trường (xem `.env.example`)

`SHEET_ID`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `TELEGRAM_ADMIN_CHAT_ID` (bỏ trống
→ cảnh báo gửi cho mọi người nhận), `GOOGLE_CREDENTIALS_JSON` (hoặc
`GOOGLE_CREDENTIALS_FILE` khi chạy local), `DRY_RUN`. Riêng `LEDGER_FILE` do `daily.yml`
đặt, chạy local bỏ trống.

## Lệnh thường dùng

```bash
pip install -r requirements.txt
pytest tests/                        # chạy unit test
DRY_RUN=1 python -m src.main         # chạy thử: in ra, KHÔNG gửi Telegram/ghi log
python -m src.main                   # chạy thật
```

> Windows PowerShell: đặt env bằng `$env:DRY_RUN=1` trước khi chạy, không dùng cú
> pháp `VAR=value cmd`.

## Khi sửa code, lưu ý

- `DRY_RUN=1` phải **không** gọi Telegram và **không** ghi `sent_log`/ledger (chỉ in ra).
- Tết Âm cần kiểm cả `tet_solar_date(today.year)` và năm kế tiếp để an toàn biên
  cuối tháng 12 → đầu tháng 1.
- Escape HTML khi nhét `{name}` / nội dung vào tin Telegram (`parse_mode=HTML`).
- Nếu đụng tới sinh lời chúc, giữ ranh giới Phase 1/Phase 2: template ở `messages.py`,
  đừng trộn logic AI vào các module khác.

## Tiến độ Phase 1 (cập nhật sau mỗi milestone)

> Đây là checklist sống. Phiên mới: đọc mục này để biết đang ở đâu, rồi
> `ls src/` + `pytest` để xác nhận thực tế (code/test là sự thật cuối cùng).
> Sau khi hoàn tất một mục, **tick `[x]` và ghi 1 dòng ghi chú** nếu có.

**Milestone A — Lõi logic thuần (không cần credentials):**

- [x] `requirements.txt`, `.gitignore`, `.env.example` (skeleton) — _đã có_
- [x] `src/config.py`
- [x] `src/lunar.py`
- [x] `src/salutation.py`
- [x] `src/events.py`
- [x] `src/messages.py`
- [x] `tests/test_lunar.py`, `tests/test_events.py` — _mở rộng thêm
      test_config.py, test_salutation.py, test_events_extra.py,
      test_messages_extra.py, test_telegram.py, test_main.py_
- [x] `pytest` xanh hết — _148 passed_

**Milestone B — I/O tích hợp (cần Google Sheet + Telegram bot):**

- [x] `src/sheets.py`
- [x] `src/telegram.py`
- [x] `src/main.py`
- [x] Chạy `DRY_RUN=1` thấy đúng danh sách tin — _verify với Sheet thật (67
      khách active), phát hiện đúng 1 sự kiện birthday, xưng hô + template +
      DRY_RUN gate đều đúng_

**Milestone C — Đóng gói & tự động hóa:**

- [x] `.github/workflows/daily.yml`
- [x] `README.md` (checklist setup từ đầu)
- [x] Chạy thử trên GitHub Actions (workflow_dispatch) thành công — _real run
      trên repo Ptuancuong/telegram-bot: 67 khách, 1 sự kiện (birthday,
      T-0, 14/07/2026), gửi Telegram thật + ghi sent_log,
      người dùng xác nhận nhận được tin_

## Phase 1: HOÀN TẤT

> Toàn bộ 3 milestone đã xong, verify end-to-end trên production (Google
> Sheet thật + Telegram thật + GitHub Actions thật). Các sự cố đã gặp và xử
> lý trong quá trình làm, để tham khảo nếu tái diễn:
>
> - Code đã qua code-reviewer (fix 1 blocking: template injection qua tên
>   khách) và qa-tester (fix 1 bug thật: sai ký tự "Tỵ" cho năm Rắn).
> - Thêm `python-dotenv` để `.env` tự nạp (trước đó phải set env var qua
>   shell thủ công).
> - Dữ liệu thật ban đầu có `birth_date` sai định dạng (dán nhầm cột kiểu Mỹ
>   m/d/yyyy) — người dùng tự sửa tay, verify lại sạch 100% bằng script kiểm
>   tra 2 lớp (parse-fail + ambiguous day/month swap).
> - GitHub Secrets (SHEET_ID, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID) bị dính
>   newline thừa khi copy-paste → gspread 404 SpreadsheetNotFound. Debug bằng
>   step in độ dài secret (không lộ giá trị). Fix tận gốc: `config.py` giờ
>   `.strip()` toàn bộ env var thay vì yêu cầu copy-paste cẩn thận.
