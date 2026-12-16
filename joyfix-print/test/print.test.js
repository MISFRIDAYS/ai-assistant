// ทดสอบบุ๊กมาร์ก "พิมพ์ปิดงาน" บนหน้าพิมพ์ใบงานจำลอง
// รัน: node --test joyfix-print/test/
const test = require('node:test');
const assert = require('node:assert');
const path = require('path');
const { chromium } = require('playwright');

const INSTALL = 'file://' + path.join(__dirname, '..', 'install.html');
const SHEET = `<!DOCTYPE html><html><head><meta charset="utf-8"><title>ใบงาน</title></head><body style="margin:0">
<div style="width:200mm;padding:10mm;font-family:sans-serif">
<h2>ใบปิดงาน</h2><p>หมายเลขงาน ITMBCH442XPC863581 #13503</p><p>ลูกค้า สมชาย ใจดี</p>
<div style="height:60mm;border:1px solid #000">รายละเอียดการซ่อม</div><p>ลงชื่อ ________</p></div></body></html>`;

let browser, code;
test.before(async () => {
  browser = await chromium.launch();
  const p = await browser.newPage();
  await p.goto(INSTALL);
  code = await p.getAttribute('#bm', 'href');
  assert.match(code, /^javascript:/);
  await p.close();
});
test.after(() => browser && browser.close());

async function sheet(ctx) {
  const p = await ctx.newPage();
  await p.route('http://joyfix.test/**', r => r.fulfill({ contentType: 'text/html; charset=utf-8', body: SHEET }));
  await p.goto('http://joyfix.test/print/13503');
  return p;
}
const run = (p) => p.evaluate(c => { (0, eval)(decodeURIComponent(c.slice('javascript:'.length))); }, code);

test('กล่องรายละเอียดซ้อนบนใบงาน จำตำแหน่งและข้อความ พิมพ์รอบเดียวไม่มีปุ่มติดไป', async () => {
  const ctx = await browser.newContext();
  let p = await sheet(ctx);
  await run(p);
  assert.match(await p.textContent('#jfp-bar'), /#13503/);

  // วางข้อความจาก Word (เอาเฉพาะตัวหนังสือ)
  await p.focus('#jfp-text');
  await p.evaluate(() => {
    const dt = new DataTransfer();
    dt.setData('text/plain', '1. เปลี่ยนลูกยางดึงกระดาษ\r\n2. ล้างหัวพิมพ์\r\n');
    dt.setData('text/html', '<b style="color:red">x</b>');
    document.getElementById('jfp-text').dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true }));
  });
  assert.strictEqual(await p.evaluate(() => document.getElementById('jfp-text').innerText), '1. เปลี่ยนลูกยางดึงกระดาษ\n2. ล้างหัวพิมพ์');
  assert.strictEqual(await p.locator('#jfp-text b').count(), 0);

  // ลากย้ายกล่อง 10 มม. ลง
  const h = await p.locator('#jfp-handle').boundingBox();
  await p.mouse.move(h.x + 50, h.y + 10);
  await p.mouse.down();
  await p.mouse.move(h.x + 50, h.y + 10 + 37.8, { steps: 5 });
  await p.mouse.up();
  await p.click('#jfp-bar button:has-text("A+")');
  const cfg = await p.evaluate(() => JSON.parse(localStorage.joyfixPrintBox));
  assert.strictEqual(cfg.top, 120);
  assert.strictEqual(cfg.size, 13);

  // หน้าพิมพ์: ไม่มีแถบ/ด้ามจับ ไม่มีกรอบ แต่มีข้อความ
  await p.emulateMedia({ media: 'print' });
  assert.strictEqual(await p.isVisible('#jfp-bar'), false);
  assert.strictEqual(await p.isVisible('#jfp-handle'), false);
  assert.strictEqual(await p.isVisible('#jfp-text'), true);
  assert.strictEqual(await p.$eval('#jfp-box', e => getComputedStyle(e).outlineStyle), 'none');
  const pdf = await p.pdf({ format: 'A4' });
  assert.ok(pdf.length > 1000);

  // พิมพ์ = เรียก print ครั้งเดียว
  await p.emulateMedia({ media: 'screen' });
  await p.evaluate(() => { window.__printed = 0; window.print = () => window.__printed++; });
  await p.click('#jfp-bar .jfp-go');
  assert.strictEqual(await p.evaluate(() => window.__printed), 1);

  // เปิดงานเดิมใหม่: ตำแหน่งและข้อความกลับมา, กดซ้ำไม่สร้างกล่องซ้อน
  await p.close();
  p = await sheet(ctx);
  await run(p);
  await run(p);
  assert.strictEqual(await p.locator('#jfp-box').count(), 1);
  assert.match(await p.evaluate(() => document.getElementById('jfp-text').innerText), /ล้างหัวพิมพ์/);
  assert.strictEqual(await p.$eval('#jfp-box', e => e.style.top), '120mm');
  await ctx.close();
});

test('ลากมุมขวาล่างปรับขนาดแล้วจำไว้', async () => {
  const ctx = await browser.newContext();
  const p = await sheet(ctx);
  await run(p);
  const b = await p.locator('#jfp-text').boundingBox();
  await p.mouse.move(b.x + b.width - 3, b.y + b.height - 3);
  await p.mouse.down();
  await p.mouse.move(b.x + b.width - 3 - 75.6, b.y + b.height - 3 + 37.8, { steps: 5 });
  await p.mouse.up();
  await p.waitForTimeout(500);
  const cfg = await p.evaluate(() => JSON.parse(localStorage.joyfixPrintBox));
  assert.deepStrictEqual([cfg.width, cfg.height], [160, 70]);
  await ctx.close();
});
