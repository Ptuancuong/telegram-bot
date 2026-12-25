# Customer Care Bot

Bot tự động: mỗi sáng 8h (giờ VN), quét Google Sheet khách hàng, phát hiện ai có
sinh nhật / Tết Tây / Tết Âm rơi vào hôm nay hoặc ngày mai, rồi gửi lời chúc
soạn sẵn về Telegram để bạn copy sang Zalo gửi khách. Hôm có nhiều tin (như ngày
Tết), mỗi tin được đánh số dạng 12/67 và chỉ tin đầu tiên kêu chuông.

Phase 2 (hiện tại): Gemini sinh lời chúc, template cố định làm fallback. Khi
thiếu `GEMINI_API_KEY`, tắt `USE_AI`, hoặc Gemini lỗi/quá tải, bot tự dùng lại
template Phase 1 — không bao giờ im lặng.

## Setup từ đầu

### 1. Tạo Google Sheet

Tạo 1 Google Sheet mới với 2 tab, đúng tên và đúng thứ tự cột:

**Tab `customers`:**

| name         | gender | birth_date | age_group | note | active | phone      |
| ------------ | ------ | ---------- | --------- | ---- | ------ | ---------- |
| Nguyễn Văn A | Nam    | 15/06/1990 |           |      | TRUE   | 0901234567 |
| Trần Thị B   | Nữ     | 01/01/1985 |           |      | TRUE   |            |

- `birth_date`: định dạng `dd/mm/yyyy`, luôn có đủ năm sinh.
- `active`: `TRUE` để bot xử lý, `FALSE` để bỏ qua.
- `gender`, `age_group`, `note`, `phone`: có thể để trống nếu không cần.
- `note`: ghi chú cho riêng bạn. Bot không dùng và không gửi cho Gemini, vì lời chúc
  chỉ chúc chung.
- `phone` (tuỳ chọn): nếu có sẽ hiện ở tiêu đề tin để nhân viên tra nhanh
  (chạm số để copy). Đặt cột ở đâu cũng được, miễn header đúng tên `phone`.

**Tab `sent_log`:** chỉ cần dòng tiêu đề, bot sẽ tự ghi thêm:

| date_sent | customer_name | event_type | notify_type | year |
| --------- | ------------- | ---------- | ----------- | ---- |

Copy `SHEET_ID` từ URL của Sheet:
`https://docs.google.com/spreadsheets/d/<SHEET_ID>/edit`

### 2. Tạo Google Service Account (để bot đọc/ghi Sheet)

1. Vào [Google Cloud Console](https://console.cloud.google.com/).
2. Tạo project mới (hoặc dùng project có sẵn).
3. Vào **APIs & Services → Library**, tìm và bật **Google Sheets API**.
4. Vào **APIs & Services → Credentials → Create Credentials → Service Account**.
   Đặt tên tuỳ ý, bấm qua các bước còn lại (không cần gán role đặc biệt).
5. Vào service account vừa tạo → tab **Keys → Add Key → Create new key → JSON**.
   File JSON sẽ tự tải về máy — **đây là bí mật, không commit lên Git**.
6. Mở file JSON, tìm giá trị `client_email` (dạng
   `xxx@xxx.iam.gserviceaccount.com`).
7. Quay lại Google Sheet đã tạo ở bước 1 → bấm **Share** → dán `client_email`
   đó vào, cấp quyền **Editor** → Send.

### 3. Tạo Telegram Bot

1. Mở Telegram, tìm **@BotFather**, gửi lệnh `/newbot`.
2. Đặt tên và username cho bot theo hướng dẫn.
3. BotFather trả về **token** dạng `123456789:ABC-...` — đây là
   `TELEGRAM_BOT_TOKEN`.
4. Mở chat với bot vừa tạo, gửi bất kỳ tin nhắn nào (ví dụ "hi") để bot nhận
   diện được chat.
5. Lấy `TELEGRAM_CHAT_ID` bằng cách mở trình duyệt, truy cập:
   `https://api.telegram.org/bot<TOKEN>/getUpdates`
   (thay `<TOKEN>` bằng token thật). Tìm trường `"chat":{"id": ...}` trong kết
   quả JSON — đó là `TELEGRAM_CHAT_ID`. Lưu ý: bot chỉ gửi được cho người **đã
   nhắn bot trước** (bấm Start), và `chat.id` là id của người gửi tin đó (không
   phải của chủ token).
   - **Gửi cho nhiều người** (vd nhân viên + bạn để theo dõi): đặt nhiều id ngăn
     cách bằng dấu phẩy, ví dụ `TELEGRAM_CHAT_ID=111111,222222`. Mỗi người nhận
     đều phải tự nhắn bot trước.
   - **Cảnh báo lỗi chỉ cho bạn**: đặt `TELEGRAM_ADMIN_CHAT_ID` là chat id của bạn.
     Tin nhắc và lời chúc vẫn gửi cho mọi người nhận, còn cảnh báo lỗi chỉ gửi cho
     bạn, không làm phiền nhân viên.

### 4. Tạo Gemini API key (để AI sinh lời chúc)

1. Vào [Google AI Studio → API keys](https://aistudio.google.com/apikey).
2. Bấm **Create API key** (chọn hoặc tạo 1 Google Cloud project). Key có dạng
   `AIza...` — **đây là bí mật, không commit lên Git**.
3. Gói miễn phí đủ dùng cho lượng khách nhỏ (mỗi ngày bot chỉ gọi API cho vài
   sự kiện). Nếu chưa muốn dùng AI, có thể bỏ trống và đặt `USE_AI=0` — bot sẽ
   dùng template cố định.

### 5. Cấu hình `.env`

```bash
cp .env.example .env
```

Điền vào `.env`:

```
SHEET_ID=<sheet id từ bước 1>
TELEGRAM_BOT_TOKEN=<token từ bước 3>
TELEGRAM_CHAT_ID=<chat id từ bước 3>
TELEGRAM_ADMIN_CHAT_ID=<chat id của bạn, bỏ trống nếu chỉ có 1 người nhận>
GOOGLE_CREDENTIALS_FILE=<đường dẫn tới file JSON từ bước 2>
GEMINI_API_KEY=<api key từ bước 4>
USE_AI=1
DRY_RUN=1
```

> Khi chạy local, dùng `GOOGLE_CREDENTIALS_FILE` trỏ tới file JSON. Khi chạy
> trên GitHub Actions, dùng `GOOGLE_CREDENTIALS_JSON` (dán nguyên nội dung file
> JSON vào 1 GitHub Secret).

### 6. Chạy thử

```bash
pip install -r requirements.txt
pytest tests/                        # unit test, không cần credentials

python -m src.main                   # đọc .env tự động (nhờ python-dotenv)
                                      # DRY_RUN=1 trong .env → chỉ in ra,
                                      # KHÔNG gửi Telegram / KHÔNG ghi log
```

Với `DRY_RUN=1`, bot **vẫn gọi Gemini** để bạn xem trước lời chúc AI thật (chỉ
chặn bước gửi Telegram + ghi log). Nếu thấy đúng danh sách và lời chúc ưng ý →
sửa `DRY_RUN=0` trong `.env` để gửi thật, rồi chạy lại `python -m src.main`.

## Triển khai tự động (GitHub Actions)

1. Push code lên GitHub repo (đừng commit `.env` hay file JSON credentials —
   đã có trong `.gitignore`).
2. Vào repo → **Settings → Secrets and variables → Actions → New repository
   secret**, thêm các secret:
   - `SHEET_ID`
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
   - `TELEGRAM_ADMIN_CHAT_ID` (chat id của bạn; bỏ qua nếu chỉ có 1 người nhận)
   - `GOOGLE_CREDENTIALS_JSON` (dán nguyên nội dung file JSON, 1 dòng)
   - `GEMINI_API_KEY` (key từ bước 4; bỏ qua nếu chạy không dùng AI)
3. Vào tab **Actions** → chọn workflow **Daily Customer Care Bot** → **Run
   workflow** để chạy thử thủ công.
4. Nếu ổn, làm tiếp mục dưới để bot tự chạy lúc 8h sáng.

## Hẹn giờ 8h sáng (Google Apps Script)

Lịch có sẵn của GitHub Actions trễ nhiều giờ (tháng 11–12/2026 thường trễ khoảng 7
giờ, có hôm 21 giờ) và không chỉnh được. Vì vậy một script nhỏ trên Google sẽ gọi bot
mỗi sáng, trong khoảng 7:45–8:15. Chỉ cài một lần, khoảng 10 phút.

**Bước 1: tạo token GitHub** (chỉ có quyền chạy workflow của repo này)

1. Mở [trang tạo token đã điền sẵn](https://github.com/settings/personal-access-tokens/new?name=telegram-bot-8h&description=Google+Apps+Script+goi+bot+luc+8h+sang&target_name=Ptuancuong&expires_in=none&actions=write).
2. Ở **Repository access**, chọn **Only select repositories** → chọn `telegram-bot`.
3. Kiểm tra phần **Permissions** có **Actions: Read and write**, rồi bấm
   **Generate token**.
4. Copy token (dạng `github_pat_...`), trang chỉ hiện một lần. **Đây là bí mật, không
   commit lên Git.**

**Bước 2: tạo script trên Google**

1. Mở [script.google.com](https://script.google.com) → **New project**. Tạo dự án
   riêng như vậy, đừng tạo từ menu của Google Sheet: ai sửa được Sheet sẽ xem được
   token.
2. Xoá sạch code mẫu (Ctrl+A rồi Delete), dán toàn bộ nội dung file
   [apps_script/daily_trigger.gs](apps_script/daily_trigger.gs), bấm **Save**. Không
   được còn dòng `function myFunction() {`, nếu còn thì bước 4 sẽ không thấy `caiDat`.
3. Bấm **Project Settings** (hình bánh răng) → **Script Properties** → **Add script
   property**. Tên là `GITHUB_TOKEN`, giá trị là token ở bước 1 → **Save script
   properties**.
4. Quay lại **Editor**, chọn hàm `caiDat` ở thanh trên, bấm **Run**.
5. Google hỏi quyền: **Review permissions** → chọn tài khoản → **Advanced** → **Go to
   … (unsafe)** → tick hết các ô quyền → **Allow**. Google cảnh báo vì đây là script
   tự viết, chưa qua kiểm duyệt.

**Kiểm tra**: khung log hiện "Xong. Bot sẽ được gọi mỗi sáng khoảng 8h.", và tab
**Actions** trên GitHub có thêm một lần chạy **Daily Customer Care Bot**.

Nếu sau này script lỗi (ví dụ token bị xoá), Google gửi email báo cho bạn. Khi đó làm
lại bước 1 rồi sửa `GITHUB_TOKEN`.

**Lịch dự phòng**: hôm nào script không gọi được, lịch của GitHub (workflow **Backup
Schedule**) vẫn chạy bot, nhưng thường muộn hơn. GitHub tự tắt lịch này khi repo công
khai 60 ngày không có commit; đồng hồ chính không bị ảnh hưởng. Muốn bật lại: tab
**Actions** → **Backup Schedule** → **Enable workflow**.

## Khi bot nhắn "⚠️ Bot cần bạn kiểm tra"

Mỗi vấn đề bot chỉ báo một lần mỗi ngày. Tin này chỉ gửi cho chat id trong
`TELEGRAM_ADMIN_CHAT_ID`; chưa đặt thì gửi cho mọi người nhận.

| Nội dung                        | Cách xử lý                                                                                  |
| ------------------------------- | ------------------------------------------------------------------------------------------- |
| Không ghi được vào `sent_log`   | Google Sheet → **Share**: cấp lại quyền **Editor** cho tài khoản đuôi `gserviceaccount.com`. |
| Không gửi được cho người nhận … | Người có chat id kết thúc bằng 4 số đó cần mở lại chat với bot và bấm **Start**.              |
| Bot gặp lỗi                     | Xem chi tiết trong tin nhắn. Bot tự thử lại ở các lần chạy sau trong ngày.                   |

## Cấu trúc code

```
src/
  config.py      # đọc env + helper giờ VN: today_vn(), tomorrow_vn(); cờ DRY_RUN
  lunar.py       # thuật toán Hồ Ngọc Đức (tz=7); dùng nhất: tet_solar_date(year)
  sheets.py      # auth service account; load_customers(), load_sent_log(), append_sent_rows()
  events.py      # quét sự kiện T-1/T-0 + Tết toàn cục; lọc theo sent_log; trả list Event
  salutation.py  # (tuổi, giới tính) -> nhóm xưng hô (gọi khách / mình xưng)
  gemini.py      # Phase 2: gọi Gemini (REST) sinh 2–3 lời chúc; lỗi -> None (fallback)
  messages.py    # build_messages: ưu tiên AI, fallback template; đóng khung Telegram <pre>
  telegram.py    # gửi tin cho mọi người nhận, cảnh báo lỗi chỉ cho người quản lý
  ledger.py      # sổ gửi trong ngày: chống gửi lặp khi Google Sheet không ghi được
  retry.py       # thử lại khi Gemini/Telegram/Google lỗi tạm thời
  main.py        # orchestrator: đọc -> quét -> render -> (gửi -> ghi log) từng tin
tests/                                # unit test, không cần credentials thật
apps_script/daily_trigger.gs          # đồng hồ 8h sáng, chạy trên Google Apps Script
.github/workflows/daily.yml           # chạy bot (được Apps Script hoặc backup.yml gọi)
.github/workflows/backup.yml          # lịch dự phòng của GitHub
```

Xem `CLAUDE.md` để biết đầy đủ quy ước, ràng buộc, và tiến độ dự án.
