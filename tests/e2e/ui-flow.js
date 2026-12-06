/**
 * E2E test giao diện (Playwright, chạy bằng Node): đăng nhập -> tra cứu MSSV -> xác nhận -> nhập OTP (đọc từ hộp thư
 * Mailpit/mail_sink) -> kết quả -> lịch sử. Chụp ảnh từng bước vào thư mục SCREENSHOT_DIR (mặc định docs/screenshots).
 *
 *   BASE_URL=http://localhost:8000 MAIL_API=http://localhost:8025 node tests/e2e/ui-flow.js
 *
 * Tham số: USERNAME (mặc định tuananh), MSSV (mặc định 52400162)
 */
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const BASE = process.env.BASE_URL || "http://localhost:8000";
const MAIL = process.env.MAIL_API || "http://localhost:8025";
const USER = process.env.USERNAME_DEMO || "tuananh";
const MSSV = process.env.MSSV || "52400162";
const OUT = process.env.SCREENSHOT_DIR || path.join(__dirname, "..", "..", "docs", "screenshots");
const SCALE = Number(process.env.SCALE || 1);

async function latestOtp(maGd) {
  for (let i = 0; i < 40; i++) {
    const list = await (await fetch(`${MAIL}/api/v1/messages`)).json();
    const m = list.messages.find((x) => x.Subject.includes(maGd) && x.Subject.includes("OTP"));
    if (m) {
      const msg = await (await fetch(`${MAIL}/api/v1/message/${m.ID}`)).json();
      const code = (msg.Text || "").match(/OTP của bạn là: (\d{6})/);
      if (code) return code[1];
    }
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error("Không tìm thấy email OTP cho " + maGd);
}

function check(cond, msg) {
  if (!cond) throw new Error("ASSERT: " + msg);
  console.log("  ✓", msg);
}

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 860 }, deviceScaleFactor: SCALE });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const shot = (name) => page.screenshot({ path: path.join(OUT, name), fullPage: true });

  console.log("E2E UI flow:", BASE);
  await page.goto(BASE + "/");
  await page.waitForURL(/login\.html/);
  await shot("01-login.png");
  await page.fill("#username", USER);
  await page.fill("#password", "wrong-password");
  await page.click("#submit");
  await page.waitForSelector("#alert:not(.hidden)");
  check((await page.textContent("#alert")).includes("Sai"), "Sai mật khẩu hiển thị lỗi");
  await page.fill("#password", "123456");
  await page.click("#submit");
  await page.waitForURL(/payment\.html/);
  await page.waitForFunction(() => document.querySelector("#payerName").value !== "");
  check(await page.$eval("#payerName", (e) => e.readOnly), "Thông tin người nộp tiền chỉ đọc");
  check(await page.$eval("#submit", (e) => e.disabled), "Nút xác nhận bị khóa khi chưa nhập MSSV");

  await page.fill("#mssv", "99999999");
  await page.waitForSelector("#mssvHint.bad");
  check((await page.textContent("#mssvHint")).includes("Không tìm thấy"), "MSSV không tồn tại báo lỗi");

  await page.fill("#mssv", MSSV);
  await page.waitForFunction(() => document.querySelector("#studentName").value !== "");
  check(await page.$eval("#submit", (e) => e.disabled), "Nút vẫn khóa khi chưa đồng ý điều khoản");
  await page.check("#agree");
  await page.waitForFunction(() => !document.querySelector("#submit").disabled);
  await page.waitForTimeout(300);
  await shot("02-payment-form.png");
  const amount = await page.textContent("#sumAmount");
  check(/\d/.test(amount), "Hiển thị số tiền cần thanh toán " + amount);

  await page.click("#submit");
  await page.waitForURL(/otp\.html\?gd=/);
  const maGd = new URL(page.url()).searchParams.get("gd");
  await page.waitForFunction(() => document.querySelector("#gd").textContent !== "—");
  await shot("03-otp.png");

  // nhập sai 1 lần
  await page.locator("#boxes input").first().click();
  await page.keyboard.type("000000");
  await page.waitForSelector("#alert:not(.hidden)");
  check((await page.textContent("#alert")).includes("còn"), "OTP sai báo số lần thử còn lại");

  const otp = await latestOtp(maGd);
  await page.locator("#boxes input").first().click();
  await page.keyboard.type(otp);
  await page.waitForURL(/result\.html/);
  await page.waitForSelector(".stamp");
  await page.waitForFunction(() => document.querySelector("#mail").textContent.startsWith("Đã gửi"), null, { timeout: 15000 });
  await page.waitForTimeout(600);
  await shot("04-result-success.png");
  check((await page.textContent("#status")).includes("Thành công"), "Kết quả giao dịch thành công");

  await page.goto(BASE + "/history.html");
  await page.waitForSelector(`tr[data-gd="${maGd}"]`);
  await shot("05-history.png");
  check(true, "Giao dịch xuất hiện trong lịch sử");

  await page.goto(BASE + `/payment.html?mssv=${MSSV}`);
  await page.waitForSelector("#mssvHint.ok");
  check((await page.textContent("#mssvHint")).includes("hoàn thành"), "Học phí vừa đóng hiển thị đã thanh toán");

  // giao diện mobile
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(BASE + "/payment.html?mssv=52400200");
  await page.waitForFunction(() => document.querySelector("#studentName").value !== "");
  await shot("06-mobile-payment.png");

  check(errors.length === 0, "Không có lỗi JavaScript trên trang" + (errors.length ? ": " + errors.join("; ") : ""));
  await browser.close();
  console.log("E2E UI PASSED · ảnh chụp tại", OUT);
})().catch((e) => {
  console.error("E2E UI FAILED:", e.message);
  process.exit(1);
});
