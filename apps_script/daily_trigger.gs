/**
 * Đồng hồ 8h sáng cho Customer Care Bot.
 *
 * Lịch có sẵn của GitHub Actions trễ nhiều giờ, nên nhờ Google Apps Script gọi bot.
 * Dán file này vào script.google.com. Từng bước cài đặt: README, mục "Hẹn giờ 8h sáng".
 */
const REPO = 'Ptuancuong/telegram-bot';
const WORKFLOW = 'daily.yml';

/** Chạy hàm này MỘT lần để cài đặt: gọi thử bot, rồi đặt lịch hằng ngày. */
function caiDat() {
  goiBot(); // token sai hay thiếu thì báo lỗi ngay tại đây, chưa đặt lịch
  ScriptApp.getProjectTriggers().forEach((trigger) => ScriptApp.deleteTrigger(trigger));
  ScriptApp.newTrigger('goiBot')
    .timeBased()
    .inTimezone('Asia/Ho_Chi_Minh')
    .everyDays(1)
    .atHour(8)
    .nearMinute(0) // Google chọn một giờ trong khoảng 7:45–8:15
    .create();
  console.log('Xong. Bot sẽ được gọi mỗi sáng khoảng 8h.');
}

/** Gọi workflow trên GitHub. Lỗi thì Google gửi email báo cho chủ script. */
function goiBot() {
  const token = PropertiesService.getScriptProperties().getProperty('GITHUB_TOKEN');
  if (!token) throw new Error('Chưa có GITHUB_TOKEN trong Script Properties.');

  const url = `https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`;
  const options = {
    method: 'post',
    contentType: 'application/json',
    headers: { Authorization: `Bearer ${token}`, Accept: 'application/vnd.github+json' },
    payload: JSON.stringify({ ref: 'main' }),
    muteHttpExceptions: true,
  };

  let error;
  for (let attempt = 1; attempt <= 3; attempt++) {
    const response = UrlFetchApp.fetch(url, options);
    const code = response.getResponseCode();
    if (code >= 200 && code < 300) {
      console.log('Đã gọi bot.');
      return;
    }
    error = `GitHub trả lỗi ${code}: ${response.getContentText()}`;
    if (code < 500) break; // sai token hoặc thiếu quyền: thử lại cũng vô ích
    if (attempt < 3) Utilities.sleep(60 * 1000);
  }
  throw new Error(error);
}
