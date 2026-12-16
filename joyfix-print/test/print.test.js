// ทดสอบบุ๊กมาร์ก "พิมพ์ปิดงาน" บนหน้าจำลองแบบ JoyFix (รายการงาน + หน้าต่างตัวอย่างก่อนพิมพ์ที่มี iframe)
// รัน: node --test joyfix-print/test/print.test.js
const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const CODE = fs.readFileSync(path.join(__dirname, '..', 'bookmarklet.txt'), 'utf8').trim();
const MM = 96 / 25.4;

// หน้ารายการงาน: มีคำว่า "หมายเลขงาน" ในช่องค้นหา (ต้องไม่ไปวางกล่องตรงนั้น) แถวที่เลือก = 13503
const LIST = `<!DOCTYPE html><html><head><meta charset="utf-8"></head><body style="margin:0;font-family:sans-serif">
<div style="height:120px">ค้นหา: <span>หมายเลขงาน▾</span> <input> <button>พิมพ์เอกสาร</button></div>
<table style="width:100%;height:500px"><tr class="x-grid-row"><td>13504</td><td>องค์การ</td></tr>
<tr class="x-grid-row x-grid-row-selected"><td>13503</td><td>องค์การบริหารส่วนตำบล ชื่อลูกค้า</td></tr></table>
<div id="win" style="position:fixed;left:0;top:0;right:0;bottom:0;background:#fff;display:flex">
  <div style="width:300px;background:#eee">ตัวอย่างก่อนพิมพ์<br><button>พิมพ์</button><select><option>ใบส่งสินค้า</option></select></div>
  <iframe src="/preview" style="flex:1;border:0"></iframe></div></body></html>`;
// เอกสาร: จัดกึ่งกลาง ไม่มีเลขที่งาน
const PREVIEW = `<!DOCTYPE html><html><head><meta charset="utf-8"></head><body style="margin:0;font-family:sans-serif">
<div style="width:190mm;margin:0 auto;padding-top:10mm"><h3 style="text-align:center">ใบส่งของ</h3>
<p>หจก.ร้านทดสอบ</p><table style="width:100%"><tr><th>ชื่อลูกค้า</th><td>องค์การบริหารส่วนตำบล</td></tr></table>
<table style="width:100%;height:60mm;border:1px solid #000"><tr><td>1. Microsoft Office</td><td>990.00</td></tr></table>
<p>ราคาสุทธิ/Total 990.00</p><div style="height:60mm"></div><p>ยศกร (เจ้าหน้าที่) ........ วิภาดา (ลูกค้า)</p></div></body></html>`;

let browser;
test.before(async () => { browser = await chromium.launch(); });
test.after(() => browser && browser.close());

async function open(ctx, pages, url, viewport) {
  const p = await ctx.newPage({ viewport: viewport || { width: 1280, height: 800 } });
  const alerts = [];
  p.on('dialog', d => { alerts.push(d.message()); d.dismiss(); });
  await p.route('http://joyfix.test/**', r => {
    const u = new URL(r.request().url()).pathname;
    r.fulfill({ contentType: 'text/html; charset=utf-8', body: pages[u] || '' });
  });
  await p.goto('http://joyfix.test' + (url || '/repair'));
  await p.waitForLoadState('load');
  return { p, alerts };
}
const run = (p) => p.evaluate(c => { (0, eval)(decodeURIComponent(c.slice('javascript:'.length))); }, CODE);
const frame = (p) => p.frames().find(f => f.url().endsWith('/preview'));
const JOYFIX = { '/repair': LIST, '/preview': PREVIEW };

async function dragBy(p, sel, f, dx, dy) {
  await f.locator(sel).scrollIntoViewIfNeeded();
  const b = await f.locator(sel).boundingBox();
  await p.mouse.move(b.x + b.width / 2, b.y + b.height / 2);
  await p.mouse.down();
  await p.mouse.move(b.x + b.width / 2 + dx, b.y + b.height / 2 + dy, { steps: 5 });
  await p.mouse.up();
}

test('JoyFix: กล่องอยู่ในเอกสารใน iframe ใช้เลขงานจากแถวที่เลือก ลาก/ขยาย/พิมพ์รอบเดียว จำไว้ครั้งหน้า', async () => {
  const ctx = await browser.newContext();
  let { p, alerts } = await open(ctx, JOYFIX);
  await run(p);
  assert.deepStrictEqual(alerts, []);
  const f = frame(p);
  assert.strictEqual(await p.locator('#jfp-box').count(), 0, 'ต้องไม่วางกล่องในหน้ารายการงาน');
  assert.match(await f.textContent('#jfp-bar'), /#13503/);
  assert.match(await f.$eval('#jfp-box', e => e.parentElement.innerText), /ใบส่งของ/);

  // วางจาก Word
  await f.evaluate(() => {
    const dt = new DataTransfer();
    dt.setData('text/plain', '1. เปลี่ยนลูกยางดึงกระดาษ\r\n2. ล้างหัวพิมพ์\r\n');
    dt.setData('text/html', '<b style="color:red">x</b>');
    document.getElementById('jfp-text').dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true }));
  });
  assert.strictEqual(await f.evaluate(() => document.getElementById('jfp-text').innerText), '1. เปลี่ยนลูกยางดึงกระดาษ\n2. ล้างหัวพิมพ์');

  // ลากย้าย 10 มม. ลง, ขยายกว้าง -20 มม. สูง +10 มม.
  const c0 = await f.evaluate(() => JSON.parse(localStorage.joyfixPrintBox4 || 'null'));
  const s0 = await f.$eval('#jfp-box', e => { const t = e.querySelector('#jfp-text');
    return [parseFloat(e.style.top), parseFloat(t.style.width), Math.round(t.offsetHeight / (96 / 25.4) * 2) / 2]; });
  assert.strictEqual(c0, null);
  await dragBy(p, '#jfp-move', f, 0, 10 * MM);
  await dragBy(p, '#jfp-grip', f, -20 * MM, 10 * MM);
  await f.click('#jfp-bar button:has-text("A+")');
  const cfg = await f.evaluate(() => JSON.parse(localStorage.joyfixPrintBox4));
  assert.ok(Math.abs(cfg.top - (s0[0] + 10)) <= 0.5, JSON.stringify([s0, cfg]));
  assert.ok(Math.abs(cfg.width - (s0[1] - 20)) <= 0.5 && Math.abs(cfg.height - (s0[2] + 10)) <= 0.5, JSON.stringify([s0, cfg]));
  assert.strictEqual(cfg.size, 13);

  // ตอนพิมพ์: ไม่มีปุ่ม/กรอบ แต่มีข้อความ
  await p.emulateMedia({ media: 'print' });
  assert.strictEqual(await f.isVisible('#jfp-bar'), false);
  assert.strictEqual(await f.isVisible('#jfp-move'), false);
  assert.strictEqual(await f.isVisible('#jfp-grip'), false);
  assert.strictEqual(await f.isVisible('#jfp-text'), true);
  assert.strictEqual(await f.$eval('#jfp-text', e => getComputedStyle(e).outlineStyle), 'none');
  await p.emulateMedia({ media: 'screen' });

  // ปุ่มพิมพ์ = พิมพ์เอกสารใน iframe ครั้งเดียว
  await f.evaluate(() => { window.__printed = 0; window.print = () => window.__printed++; });
  await p.evaluate(() => { window.__printed = 0; window.print = () => window.__printed++; });
  await f.click('#jfp-bar .jfp-go');
  assert.strictEqual(await f.evaluate(() => window.__printed), 1);
  assert.strictEqual(await p.evaluate(() => window.__printed), 0);

  // เปิดใหม่: ตำแหน่งและข้อความกลับมา เรียกซ้ำไม่ซ้อนกล่อง
  await p.close();
  ({ p } = await open(ctx, JOYFIX));
  await run(p);
  await run(p);
  const f2 = frame(p);
  assert.strictEqual(await f2.locator('#jfp-box').count(), 1);
  assert.match(await f2.evaluate(() => document.getElementById('jfp-text').innerText), /ล้างหัวพิมพ์/);
  assert.strictEqual(await f2.$eval('#jfp-box', e => e.style.top), cfg.top + 'mm');
  await ctx.close();
});

test('เอกสารจัดกึ่งกลาง: กล่องอยู่ที่เดิมเทียบกับเอกสาร ไม่ว่าจอกว้างแค่ไหน (= ตรงกับกระดาษ)', async () => {
  const offs = [];
  for (const width of [1000, 1600]) {
    const ctx = await browser.newContext();
    const { p } = await open(ctx, JOYFIX, '/repair', { width, height: 900 });
    await run(p);
    offs.push(await frame(p).evaluate(() => {
      const b = document.getElementById('jfp-text').getBoundingClientRect();
      const s = document.getElementById('jfp-box').parentElement.getBoundingClientRect();
      return Math.round(b.left - s.left) + ',' + Math.round(b.top - s.top);
    }));
    await ctx.close();
  }
  assert.strictEqual(offs[0], offs[1]);
});

test('หน้าที่ซ่อนทุกอย่างนอกเอกสารตอนพิมพ์: กล่องยังพิมพ์ออก', async () => {
  const ctx = await browser.newContext();
  const body = `<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    @media print { body * { visibility: hidden } .print, .print * { visibility: visible } .print { position: absolute; top: 0 } }
    </style></head><body><div>ค้นหา หมายเลขงาน</div><div style="height:300px">รายการงาน</div>
    <div class="print" style="width:200mm;height:250mm">ใบส่งของ<p>ชื่อลูกค้า ทดสอบ</p><p>ราคาสุทธิ 100.00</p></div></body></html>`;
  const { p } = await open(ctx, { '/a': body }, '/a');
  await run(p);
  assert.strictEqual(await p.$eval('#jfp-box', e => e.parentElement.className), 'print');
  await p.keyboard.type('เปลี่ยนแบต');
  await p.emulateMedia({ media: 'print' });
  assert.strictEqual(await p.$eval('#jfp-text', e => getComputedStyle(e).visibility), 'visible');
  assert.strictEqual(await p.isVisible('#jfp-bar'), false);
  await ctx.close();
});

test('ยังไม่ได้เปิดหน้าตัวอย่างก่อนพิมพ์: บอกให้กดพิมพ์เอกสารก่อน', async () => {
  const ctx = await browser.newContext();
  const { p, alerts } = await open(ctx, { '/repair': '<p>ค้นหา <span>หมายเลขงาน</span></p><p>13503 งาน</p>' });
  await run(p);
  assert.match(alerts[0], /พิมพ์เอกสาร/);
  await ctx.close();
});

test('หน้า PDF: แจ้งว่าใช้กับ PDF ไม่ได้', async () => {
  const ctx = await browser.newContext();
  const { p, alerts } = await open(ctx, { '/b': '<embed type="application/pdf" src="x.pdf">' }, '/b');
  await run(p);
  assert.match(alerts[0], /PDF/);
  await ctx.close();
});

test('เกิดข้อผิดพลาด: แจ้งข้อความแทนการเงียบ', async () => {
  const ctx = await browser.newContext();
  const { p, alerts } = await open(ctx, { '/d': PREVIEW }, '/d');
  await p.evaluate(() => { document.createTreeWalker = () => { throw new Error('boom'); }; });
  await run(p);
  assert.match(alerts[0], /ผิดพลาด[\s\S]*boom/);
  await ctx.close();
});

// หน้ารายการงานที่มีปุ่ม "ดูข้อมูล": กดแล้วเปิดหน้าต่างรายละเอียด (ExtJS) ช้า ๆ
const DETAIL_WIN = `<div class="x-window" style="position:fixed;left:50px;top:50px;width:700px;height:500px;background:#fff;z-index:9">
  <div class="x-header">รายละเอียดงาน <span class="x-tool"><img class="x-tool-img x-tool-close" style="width:16px;height:16px"></span></div>
  <table><tr><td>หมายเลขงาน</td><td>ITMBCH442 #13503</td></tr>
  <tr><td>ความต้องการลูกค้า</td><td>เครื่องช้า</td></tr>
  <tr><td>หมายเหตุการทำงาน</td><td><div>1. เปลี่ยน SSD 512GB</div><div>2. ลง Windows 11 + Office</div></td></tr>
  <tr><td>ผู้ซ่อม</td><td>ยศกร</td></tr></table></div>`;
const LIST_BTN = LIST.replace('<button>พิมพ์เอกสาร</button>',
  `<a class="x-btn" id="view"><span>ดูข้อมูล</span></a><button>พิมพ์เอกสาร</button>
  <script>
    window.viewClicks = 0;
    document.getElementById('view').addEventListener('click', () => { window.viewClicks++; setTimeout(() => {
      document.body.insertAdjacentHTML('beforeend', ${JSON.stringify(DETAIL_WIN)});
      document.querySelector('.x-tool-close').addEventListener('click', e => e.target.closest('.x-window').remove());
    }, 400); });
  </script>`);

test('ดึง "หมายเหตุการทำงาน" อัตโนมัติ: กดดูข้อมูลให้ อ่าน แล้วปิดหน้าต่างรายละเอียด', async () => {
  const ctx = await browser.newContext();
  const { p } = await open(ctx, { '/repair': LIST_BTN, '/preview': PREVIEW });
  await run(p);
  const f = frame(p);
  await f.waitForFunction(() => document.getElementById('jfp-text').innerText.trim() !== '', null, { timeout: 8000 });
  assert.strictEqual(await f.evaluate(() => document.getElementById('jfp-text').innerText), '1. เปลี่ยน SSD 512GB 2. ลง Windows 11 + Office');
  assert.strictEqual(await p.evaluate(() => window.viewClicks), 1);
  assert.strictEqual(await p.locator('.x-window').count(), 0, 'ต้องปิดหน้าต่างรายละเอียดที่เปิดให้');
  assert.match(await f.textContent('#jfp-bar'), /ดึง "หมายเหตุการทำงาน" จาก JoyFix แล้ว/);

  // เปิดครั้งต่อไป มีข้อความที่จำไว้แล้ว = ไม่กดดูข้อมูลซ้ำ
  await p.reload();
  await p.waitForLoadState('load');
  await run(p);
  await p.waitForTimeout(1500);
  assert.strictEqual(await p.evaluate(() => window.viewClicks), 0);
  assert.match(await frame(p).evaluate(() => document.getElementById('jfp-text').innerText), /SSD/);
  await ctx.close();
});

test('หน้ารายละเอียดเปิดอยู่แล้ว (ป้ายกับค่าแยกกัน): อ่านเลยไม่กดอะไร', async () => {
  const ctx = await browser.newContext();
  const opened = LIST.replace('</body>', `<div class="x-window" style="position:fixed;left:0;top:0;width:600px;height:300px;z-index:9">
    <div>หมายเลขงาน: 13503</div><div class="x-form-item"><label>หมายเหตุการทำงาน:</label>
    <div class="x-form-display-field">ทำความสะอาดพัดลม</div></div><div>ผู้ซ่อม: ยศกร</div></div></body>`);
  const { p } = await open(ctx, { '/repair': opened, '/preview': PREVIEW });
  await run(p);
  const f = frame(p);
  assert.strictEqual(await f.evaluate(() => document.getElementById('jfp-text').innerText), 'ทำความสะอาดพัดลม');
  await ctx.close();
});

test('หน้ารายละเอียดของงานอื่นเปิดอยู่: ไม่เอามาใส่ผิดงาน', async () => {
  const ctx = await browser.newContext();
  const other = LIST.replace('</body>', DETAIL_WIN.replace('#13503', '#13499') + '</body>');
  const { p } = await open(ctx, { '/repair': other, '/preview': PREVIEW });
  await run(p);
  await p.waitForTimeout(300);
  assert.strictEqual(await frame(p).evaluate(() => document.getElementById('jfp-text').innerText), '');
  await ctx.close();
});

test('ไม่ได้เลือกแถวงาน: แถบบอกว่าไม่รู้เลขที่งาน (ไม่เงียบ)', async () => {
  const ctx = await browser.newContext();
  const { p } = await open(ctx, { '/repair': LIST_BTN.replace(' x-grid-row-selected', ''), '/preview': PREVIEW });
  await run(p);
  assert.match(await frame(p).textContent('#jfp-bar'), /v8[\s\S]*ไม่รู้เลขที่งาน/);
  await ctx.close();
});

test('แถวที่เลือกบอกด้วย aria-selected (ExtJS รุ่นใหม่) ก็ใช้ได้', async () => {
  const ctx = await browser.newContext();
  const page = LIST_BTN.replace('class="x-grid-row x-grid-row-selected"', 'class="x-grid-row" aria-selected="true"');
  const { p } = await open(ctx, { '/repair': page, '/preview': PREVIEW });
  await run(p);
  const f = frame(p);
  await f.waitForFunction(() => document.getElementById('jfp-text').innerText.trim() !== '', null, { timeout: 8000 });
  assert.match(await f.textContent('#jfp-bar'), /#13503/);
  await ctx.close();
});

test('หน้าแบบที่ผู้ใช้เจอ: รายการงานอยู่ใน iframe ใหญ่ เอกสารอยู่ใน iframe เล็กข้างใน → ยังหาเอกสารเจอ', async () => {
  const ctx = await browser.newContext();
  const shell = `<!DOCTYPE html><html><body style="margin:0"><iframe src="/repair" style="width:100%;height:780px;border:0"></iframe></body></html>`;
  const { p, alerts } = await open(ctx, { '/': shell, '/repair': LIST_BTN, '/preview': PREVIEW }, '/');
  await p.waitForTimeout(500);
  await run(p);
  assert.deepStrictEqual(alerts, []);
  const f = frame(p);
  assert.strictEqual(await f.locator('#jfp-box').count(), 1);
  assert.match(await f.textContent('#jfp-bar'), /v8 #13503/);
  await f.waitForFunction(() => document.getElementById('jfp-text').innerText.trim() !== '', null, { timeout: 8000 });
  await ctx.close();
});

test('คำในเอกสารถูกแบ่งหลายแท็ก (<b>ราคา</b>สุทธิ): ยังหาเอกสารเจอ', async () => {
  const ctx = await browser.newContext();
  const doc = `<!DOCTYPE html><html><head><meta charset="utf-8"></head><body><div style="width:190mm;height:250mm;margin:auto">
    <p><b>ราคา</b>สุทธิ/<i>Total</i> 990.00</p></div></body></html>`;
  const { p, alerts } = await open(ctx, { '/repair': LIST.replace('/preview', '/doc'), '/doc': doc });
  await run(p);
  assert.deepStrictEqual(alerts, []);
  assert.strictEqual(await p.frames().find(x => x.url().endsWith('/doc')).locator('#jfp-box').count(), 1);
  await ctx.close();
});

test('ไม่เจอเอกสาร: ข้อความบอกว่าค้นกี่ชั้น แต่ละชั้นมีอะไร', async () => {
  const ctx = await browser.newContext();
  const { p, alerts } = await open(ctx, { '/repair': '<p>หน้าว่าง ๆ</p>' });
  await run(p);
  assert.match(alerts[0], /v8: ไม่เจอเอกสาร.*ชั้น0:/);
  await ctx.close();
});

test('หน้าจริงของ JoyFix: แผง "รายละเอียด" ใต้รายการงาน ป้ายกับข้อความอยู่บรรทัดเดียว ต่อด้วยหมายเหตุการออกบิล', async () => {
  const ctx = await browser.newContext();
  const panel = `<div class="x-panel" style="height:300px;overflow:auto"><div>รายละเอียด</div>
    <table><tr><td>หมายเลขงาน</td><td>ITMXX #13503</td></tr><tr><td>ความต้องการลูกค้า</td><td>ตรวจเช็คและโทรแจ้งก่อนซ่อม</td></tr></table>
    <table><tr><th>ลำดับ</th><th>รายการ</th></tr><tr><td>1.</td><td>ค่าบริการ</td></tr><tr><td colspan="2">ราคาสุทธิ/Total 0.00</td></tr></table>
    <div><b>หมายเหตุการทำงาน:</b> 1.อาการเข้า window ไม่ได้ 2.ตรวจเช็คแล้วพบว่า ตัวเครื่องไม่เจอwindows ในSSD
    7.โทรแจ้งลูกค้าเครื่องเสร็จ (เครื่องอยู่หน้าร้าน)<br><b>หมายเหตุการออกบิล:</b>ดกเกเดเกดก</div></div>`;
  const page = LIST_BTN.replace('<div id="win"', panel + '<div id="win"');
  const { p } = await open(ctx, { '/repair': page, '/preview': PREVIEW });
  await run(p);
  const f = frame(p);
  await f.waitForFunction(() => document.getElementById('jfp-text').innerText.trim() !== '', null, { timeout: 8000 });
  const t = await f.evaluate(() => document.getElementById('jfp-text').innerText);
  assert.match(t, /^1\.อาการเข้า window ไม่ได้ 2\.ตรวจเช็คแล้วพบว่า[\s\S]*7\.โทรแจ้งลูกค้าเครื่องเสร็จ \(เครื่องอยู่หน้าร้าน\)$/);
  assert.doesNotMatch(t, /ออกบิล|ดกเก/);
  assert.strictEqual(await p.evaluate(() => window.viewClicks), 0, 'แผงรายละเอียดเปิดอยู่แล้ว ไม่ต้องกดดูข้อมูล');
  await ctx.close();
});

test('รูปแบบเหมือนใบจาก Word: หัวข้อ "หมายเหตุการซ่อม:" ตัวหนาขีดเส้นใต้ และพิมพ์ออกในกระดาษ', async () => {
  const ctx = await browser.newContext();
  const { p } = await open(ctx, { '/repair': LIST_BTN, '/preview': PREVIEW });
  await run(p);
  const f = frame(p);
  await f.waitForFunction(() => document.getElementById('jfp-text').innerText.trim() !== '', null, { timeout: 8000 });
  assert.strictEqual(await f.textContent('#jfp-head'), 'หมายเหตุการซ่อม:');
  const st = await f.$eval('#jfp-head', e => [getComputedStyle(e).fontWeight, getComputedStyle(e).textDecorationLine]);
  assert.deepStrictEqual(st, ['700', 'underline']);
  await p.emulateMedia({ media: 'print' });
  assert.strictEqual(await f.isVisible('#jfp-head'), true);
  await ctx.close();
});

test('อัตโนมัติ: กล่องกึ่งกลางใต้เอกสาร ตอนพิมพ์อยู่ล่างกลางกระดาษ ไม่ต้องลาก และตัดหมายเหตุการออกบิลทิ้ง', async () => {
  const ctx = await browser.newContext();
  const panel = `<div style="height:200px;overflow:auto"><div>หมายเลขงาน ITMXX #13503</div>
    <div><b>หมายเหตุการทำงาน:</b> 1.ลง Office ใหม่ 2.Backupข้อมูลลูกค้า 7.สามารถเปิดใช้งานโปรแกรม Microsoft Office 2021 Pro Plus หมายเหตุการออกบิล: Microsoft Office 2021 Pro Plus Key For PC NFR9B-XXXX</div></div>`;
  const page = LIST_BTN.replace('<div id="win"', panel + '<div id="win"');
  const { p } = await open(ctx, { '/repair': page, '/preview': PREVIEW });
  await run(p);
  const f = frame(p);
  await f.waitForFunction(() => document.getElementById('jfp-text').innerText.trim() !== '', null, { timeout: 8000 });
  const t = await f.evaluate(() => document.getElementById('jfp-text').innerText);
  assert.match(t, /^1\.ลง Office ใหม่ 2\.Backupข้อมูลลูกค้า 7\.สามารถเปิดใช้งานโปรแกรม Microsoft Office 2021 Pro Plus$/);

  // บนจอ: กึ่งกลางของเอกสาร อยู่ใต้เอกสาร
  const pos = await f.evaluate(() => {
    const b = document.getElementById('jfp-box').getBoundingClientRect(), s = document.getElementById('jfp-box').parentElement.getBoundingClientRect();
    return { l: Math.round(b.left - s.left), r: Math.round(s.right - b.right), below: b.top >= s.top + document.getElementById('jfp-box').parentElement.offsetHeight - 2 };
  });
  assert.ok(Math.abs(pos.l - pos.r) <= 2 && pos.below, JSON.stringify(pos));

  // ตอนพิมพ์: ติดล่างกลางของกระดาษ
  await p.emulateMedia({ media: 'print' });
  const pr = await f.$eval('#jfp-box', e => { const c = getComputedStyle(e); return [c.position, c.bottom, c.marginLeft === c.marginRight]; });
  assert.deepStrictEqual(pr, ['fixed', '30.2362px', true]);
  await ctx.close();
});
