// ทดสอบทั้งเส้นทาง: ลูกค้าแจ้งซ่อมใน LINE → ใบแจ้งซ่อม → พนักงานรับงานใน JoyFix → ลูกค้าเห็นเลขที่งาน/สถานะ
// รัน: node --test joyfix-line/test/
const test = require('node:test');
const assert = require('node:assert');
const { makeEnv } = require('./gas-mock');

const USER = 'U1234567890abcdef1234567890abcdef';

function setup(lineReply) {
  const env = makeEnv({ quiet: true, lineReply: lineReply || ((url) => {
    if (url.endsWith('/v2/bot/info')) return { code: 200, body: { basicId: '@shop', displayName: 'ร้านทดสอบ' } };
    if (url.endsWith('/quota')) return { code: 200, body: { type: 'limited', value: 300 } };
    if (url.endsWith('/quota/consumption')) return { code: 200, body: { totalUsage: 10 } };
    if (url.includes('/profile/')) return { code: 200, body: { displayName: 'คุณเอ' } };
    return { code: 200, body: {} };
  }) });
  env.props.lineToken = 'tok';
  env.g('lineInfo_')(true);
  env.g('saveUsers_')({ staff1: { name: 'ยศกร' } });
  return env;
}

function webhook(env, events) {
  env.fetches.length = 0;
  const key = env.g('lineKey_')();
  env.g('doPost')({ parameter: { line: key }, postData: { contents: JSON.stringify({ events }) } });
  return env.fetches.filter(f => f.url.endsWith('/reply')).map(f => f.body.messages);
}

const msg = (text) => ({ type: 'message', replyToken: 'r', source: { type: 'user', userId: USER }, message: { type: 'text', text } });

function submitForm(env, fields) {
  const tok = env.g('formToken_')(USER);
  return env.g('doPost')({ parameter: Object.assign({ action: 'req_submit', u: tok, nonce: 'n1',
    service: 'นำเครื่องมาที่ร้าน' }, fields) });
}

const DETAIL = (no, phone, status) => [
  'เลขที่งาน\t' + no, 'ชื่อลูกค้า\tสมชาย ใจดี', 'มือถือ\t' + phone, 'ชนิดของงาน\tPrinter',
  'สถานะการทำงาน\t' + status, 'หมายเหตุการทำงาน\t', 'ความต้องการลูกค้า\tกระดาษติด',
].join('\n');

test('เมนู แจ้งซ่อม ตอบปุ่มเปิดฟอร์มที่มีลายเซ็น', () => {
  const env = setup();
  const [m] = webhook(env, [msg('แจ้งซ่อม')]);
  const uri = m[0].contents.footer.contents[0].action.uri;
  assert.match(uri, /\?req=/);
  assert.ok(uri.length < 1000);
  const page = env.g('doGet')({ parameter: { req: decodeURIComponent(uri.split('req=')[1]) } });
  assert.match(page.html, /ส่งแจ้งซ่อม/);
  // ปลอมลายเซ็น = เปิดไม่ได้
  const bad = env.g('doGet')({ parameter: { req: USER + '.xxxxxxxxxxxxxxxxxxxxxx' } });
  assert.match(bad.html, /ลิงก์ไม่ถูกต้อง/);
});

test('ลูกค้าพิมพ์ชื่อ+เบอร์มาเอง → ได้ปุ่มฟอร์มที่กรอกเบอร์และอาการไว้ให้', () => {
  const env = setup();
  const [m] = webhook(env, [msg('สมชาย 081-234-5678 ปริ้นเตอร์กระดาษติด')]);
  const uri = m[0].contents.footer.contents[0].action.uri;
  const q = new URLSearchParams(uri.split('?')[1]);
  const page = env.g('doGet')({ parameter: { req: q.get('req'), pf: q.get('pf') } });
  assert.match(page.html, /value="0812345678"/);
  assert.match(page.html, /สมชาย ปริ้นเตอร์กระดาษติด/);
  // ข้อความทั่วไปไม่มีเบอร์ = ไม่ตอบ (ให้พนักงานคุยเอง)
  assert.strictEqual(webhook(env, [msg('สวัสดีครับ')]).length, 0);
});

test('ทั้งเส้นทาง: แจ้งซ่อม → ใบแจ้งซ่อม → เตือนพนักงาน → รับงาน → ลูกค้าเห็นเลขที่งานและสถานะ', () => {
  const env = setup();
  env.props.alertEmail = 'shop@example.com';

  // 1) ส่งฟอร์ม
  const done = submitForm(env, { name: 'สมชาย ใจดี', phone: '081-234-5678', device: 'Epson L3110', symptom: 'กระดาษติด' });
  assert.match(done.html, /เลขคำขอ <b>#R1<\/b>/);
  assert.match(done.html, /line\.me\/R\/oaMessage\/%40shop/);
  assert.strictEqual(env.mails.length, 1, 'ส่งอีเมลแจ้งพนักงาน');
  assert.match(env.mails[0].body, /#R1[\s\S]*081-234-5678/);

  // กดส่งซ้ำ (nonce เดิม) = ไม่สร้างคำขอใหม่
  const again = submitForm(env, { name: 'สมชาย ใจดี', phone: '0812345678', device: 'Epson L3110', symptom: 'กระดาษติด' });
  assert.match(again.html, /ไม่ได้สร้างซ้ำ/);
  assert.strictEqual(env.g('allReqs_')().length, 1);

  // 2) ลูกค้ากดส่ง "ใบแจ้งซ่อม #R1-รหัส" → ได้การ์ดใบแจ้งซ่อม (ตอบกลับ ฟรี)
  const text = env.g('reqText_')(env.g('findReq_')('R1'));
  const [card] = webhook(env, [msg(text)]);
  assert.strictEqual(card[0].altText, 'ใบแจ้งซ่อม #R1 สถานะ: รอร้านรับงาน');
  // รหัสผิด / LINE คนอื่น
  assert.match(webhook(env, [msg('ใบแจ้งซ่อม #R1-AAAA')])[0][0].text, /ไม่พบ/);

  // 3) ติดตามงาน ก่อนร้านรับ = เห็นใบแจ้งซ่อม
  assert.match(webhook(env, [msg('ติดตามงาน')])[0][0].altText, /ใบแจ้งซ่อม #R1/);

  // 4) JSONP ให้บุ๊กมาร์ก
  const js = env.g('doGet')({ parameter: { pending: 'staff1', cb: 'jflcb1' } }).text;
  const items = JSON.parse(js.replace(/^jflcb1\(|\);$/g, '')).items;
  assert.strictEqual(items[0].id, 'R1');
  assert.strictEqual(items[0].phone, '0812345678');
  assert.match(env.g('doGet')({ parameter: { pending: 'nope', cb: 'x' } }).text, /"error"/);
  assert.strictEqual(env.g('doGet')({ parameter: { pending: 'staff1', cb: 'alert(1)//' } }).text, '');

  // 5) พนักงานบันทึกใน JoyFix แล้วกดบุ๊กมาร์กที่งาน: เบอร์ตรง → ผูกเอง + ส่งเลขที่งานหาลูกค้า
  env.fetches.length = 0;
  const staff = env.g('doPost')({ parameter: { token: 'staff1', text: DETAIL('13458', '081 234 5678', 'รอซ่อม'), req: 'R1' } });
  assert.match(staff.html, /ผูกงาน #13458 กับใบแจ้งซ่อม LINE #R1/);
  assert.match(staff.html, /ส่งเลขที่งานให้ลูกค้าทาง LINE แล้ว/);
  const push = env.fetches.find(f => f.url.endsWith('/push'));
  assert.strictEqual(push.body.to, USER);
  assert.match(push.body.messages[0].text, /เลขที่งาน #13458/);
  assert.strictEqual(env.g('findReq_')('R1').status, 'รับงานเข้าระบบแล้ว');

  // 6) ติดตามงาน = เห็นใบงาน JoyFix (คำขอที่รับแล้วไม่แสดงซ้ำ)
  const [t] = webhook(env, [msg('ติดตามงาน')]);
  assert.strictEqual(t.length, 1);
  assert.strictEqual(t[0].altText, 'ใบงาน #13458 สถานะ: รอซ่อม');

  // 7) หน้ารายการงาน: อัปเดตสถานะหลายงานพร้อมกัน
  const grid = JSON.stringify([{ h: ['เลขที่งาน', 'ลูกค้า', 'สถานะการทำงาน'],
    r: [['13458', 'สมชาย', 'กำลังซ่อม'], ['99999', 'คนอื่น', 'รอซ่อม']] }]);
  const sync = env.g('doPost')({ parameter: { token: 'staff1', text: 'รายการงาน', grid } });
  assert.match(sync.html, /สถานะเปลี่ยน <b>1<\/b>/);
  assert.strictEqual(webhook(env, [msg('ติดตามงาน')])[0][0].altText, 'ใบงาน #13458 สถานะ: กำลังซ่อม');
  // เบอร์โทรเก็บเป็นข้อความ ไม่หาย 0 หน้า
  assert.strictEqual(env.sheet('งาน').data[1][13], '0812345678');
});

test('เบอร์ไม่ตรง → ไม่ผูกเอง พนักงานกดผูกจากรายการได้', () => {
  const env = setup();
  submitForm(env, { name: 'เอ', phone: '0899999999', symptom: 'จอดับ' });
  const page = env.g('doPost')({ parameter: { token: 'staff1', text: DETAIL('500', '0811111111', 'รอซ่อม') } });
  assert.doesNotMatch(page.html, /ผูกงาน #500/);
  assert.match(page.html, /ผูกกับงาน #500/);
  const linked = env.g('doPost')({ parameter: { token: 'staff1', action: 'line_link', reqId: 'R1', jobNo: '500' } });
  assert.match(linked.html, /ผูกงาน #500 กับใบแจ้งซ่อม LINE #R1/);
  // บุ๊กมาร์กที่ถูกลบ = ทำไม่ได้
  const bad = env.g('doPost')({ parameter: { token: 'xxx', action: 'line_link', reqId: 'R1', jobNo: '500' } });
  assert.match(bad.html, /ใช้ไม่ได้แล้ว/);
});

test('ตรวจฟอร์ม + จำกัดคำขอค้างต่อคน', () => {
  const env = setup();
  assert.match(submitForm(env, { name: 'เอ', phone: '123', symptom: 'x' }).html, /เบอร์โทรไม่ถูกต้อง/);
  assert.match(submitForm(env, { name: '', phone: '0812345678', symptom: 'x' }).html, /กรุณากรอกชื่อ/);
  for (let i = 0; i < 3; i++) submitForm(env, { name: 'เอ', phone: '0812345678', symptom: 'งาน ' + i, nonce: 'n' + i });
  assert.match(submitForm(env, { name: 'เอ', phone: '0812345678', symptom: 'งาน 4', nonce: 'n9' }).html, /รอร้านรับงานอยู่แล้ว 3/);
});

test('ตัวเตือน: เตือนเมื่อค้างเกิน 15 นาที ซ้ำทุก 60 นาที เฉพาะ 8:00–20:00', () => {
  const env = setup();
  env.props.alertEmail = 'shop@example.com';
  submitForm(env, { name: 'เอ', phone: '0812345678', symptom: 'จอดับ' });
  assert.strictEqual(env.mails.length, 1);
  env.setNow(new Date('2026-12-16T10:10:00+07:00')); env.g('lineRemind')();
  assert.strictEqual(env.mails.length, 1, 'ยังไม่ครบ 15 นาที');
  env.setNow(new Date('2026-12-16T10:20:00+07:00')); env.g('lineRemind')();
  assert.strictEqual(env.mails.length, 2);
  assert.match(env.mails[1].subject, /ยังไม่มีคนรับงาน/);
  env.setNow(new Date('2026-12-16T10:50:00+07:00')); env.g('lineRemind')();
  assert.strictEqual(env.mails.length, 2, 'ยังไม่ครบ 60 นาทีจากครั้งก่อน');
  env.setNow(new Date('2026-12-16T21:30:00+07:00')); env.g('lineRemind')();
  assert.strictEqual(env.mails.length, 2, 'นอกเวลา');
});

test('พนักงานผูก LINE รับแจ้งเตือน + กันโควตา', () => {
  let usage = 10;
  const env = setup((url) => {
    if (url.endsWith('/v2/bot/info')) return { code: 200, body: { basicId: '@shop', displayName: 'ร้าน' } };
    if (url.endsWith('/quota')) return { code: 200, body: { type: 'limited', value: 300 } };
    if (url.endsWith('/quota/consumption')) return { code: 200, body: { totalUsage: usage } };
    return { code: 200, body: {} };
  });
  env.props.alertLine = '1';
  const code = env.g('staffCode_')('staff1');
  const staffMsg = { type: 'message', replyToken: 'r', source: { type: 'user', userId: 'Ustaff' }, message: { type: 'text', text: 'พนักงาน ' + code } };
  assert.match(webhook(env, [staffMsg])[0][0].text, /ผูก LINE นี้กับพนักงาน ยศกร/);
  env.fetches.length = 0;
  submitForm(env, { name: 'เอ', phone: '0812345678', symptom: 'จอดับ' });
  assert.ok(env.fetches.some(f => f.url.endsWith('/multicast') && f.body.to[0] === 'Ustaff'));
  usage = 260; // เหลือ 40 < สำรอง 50
  env.fetches.length = 0;
  submitForm(env, { name: 'เอ', phone: '0812345678', symptom: 'อีกงาน', nonce: 'n2' });
  assert.ok(!env.fetches.some(f => f.url.endsWith('/multicast')), 'โควตาใกล้หมด ไม่ส่งแจ้งพนักงาน');
});

test('เบอร์โทร / อายุเวลา', () => {
  const env = setup();
  assert.strictEqual(env.g('phoneDigits_')('+66 81-234-5678'), '0812345678');
  assert.strictEqual(env.g('findPhone_')('โทร 02 123 4567 ครับ'), '021234567');
  assert.strictEqual(env.g('findPhone_')('ราคา 1500 บาท'), '');
  assert.strictEqual(env.g('ageMin_')('16/12/2026 9:30'), 30);
});

test('บุ๊กมาร์กรวมเป็นบรรทัดเดียวแล้วยังเป็นโค้ดที่ถูกต้อง', () => {
  const env = setup();
  const bm = env.g('bookmarkletFor_')('staff1');
  assert.ok(bm.startsWith('javascript:'));
  assert.doesNotThrow(() => new Function(bm.slice('javascript:'.length)));
});

test('SN: กรอกในฟอร์ม / พิมพ์ SN: ในแชท → ขึ้นในใบแจ้งซ่อม และส่งให้บุ๊กมาร์กกรอก', () => {
  const env = setup();
  const [m] = webhook(env, [msg('SN: x7kq12345 เปิดไม่ติด')]);
  const q = new URLSearchParams(m[0].contents.footer.contents[0].action.uri.split('?')[1]);
  const page = env.g('doGet')({ parameter: { req: q.get('req'), pf: q.get('pf') } });
  assert.match(page.html, /name="sn" value="X7KQ12345"/);
  assert.match(page.html, /เปิดไม่ติด/);
  assert.doesNotMatch(page.html, /textarea[^>]*>[^<]*X7KQ/);
  submitForm(env, { name: 'เอ', phone: '0812345678', symptom: 'จอดับ', sn: 'abc-999' });
  assert.strictEqual(env.g('findReq_')('R1').sn, 'ABC-999');
  const items = JSON.parse(env.g('doGet')({ parameter: { pending: 'staff1', cb: 'c' } }).text.replace(/^c\(|\);$/g, '')).items;
  assert.strictEqual(items[0].sn, 'ABC-999');
  const card = env.g('reqFlex_')(env.g('findReq_')('R1'));
  assert.ok(JSON.stringify(card).includes('ABC-999'));
});

test('รับงานแล้วส่งลิงก์ใบงานของ JoyFix (อ่านจากหน้างาน) + การ์ดมีปุ่มเปิดลิงก์ JoyFix', () => {
  const env = setup();
  submitForm(env, { name: 'สมชาย', phone: '0812345678', symptom: 'กระดาษติด' });
  env.fetches.length = 0;
  const links = JSON.stringify(['https://joyfix.example/app/index.php', 'https://joyfix.example/logo.png',
    'https://api.qrserver.com/v1/create-qr-code/?size=150x150&data=' + encodeURIComponent('https://joyfix.example/t/13458?k=ab')]);
  const page = env.g('doPost')({ parameter: { token: 'staff1', text: DETAIL('13458', '0812345678', 'รอซ่อม'),
    links, page: 'https://joyfix.example/app/index.php', bg: '1' } });
  assert.strictEqual(page.html.includes('<h2>OK</h2>'), true, 'โหมดเบื้องหลังตอบสั้น');
  const push = env.fetches.find(f => f.url.endsWith('/push'));
  assert.match(push.body.messages[0].text, /https:\/\/joyfix\.example\/t\/13458\?k=ab/);
  const btn = push.body.messages[1].contents.footer.contents[0].action;
  assert.strictEqual(btn.uri, 'https://joyfix.example/t/13458?k=ab');
  // บุ๊กมาร์กถามสถานะคำขอ
  const st = JSON.parse(env.g('doGet')({ parameter: { pending: 'staff1', cb: 'c', reqId: 'R1' } }).text.replace(/^c\(|\);$/g, ''));
  assert.deepStrictEqual([st.req.linked, st.req.jobNo, st.req.trackUrl], [true, '13458', 'https://joyfix.example/t/13458?k=ab']);
  // ติดตามงาน = การ์ดลิงก์ JoyFix
  const [t] = webhook(env, [msg('ติดตามงาน')]);
  assert.strictEqual(t[0].contents.footer.contents[0].action.uri, 'https://joyfix.example/t/13458?k=ab');
});

test('ลิงก์ JoyFix: แม่แบบ {no} จากผู้ดูแล / พนักงานวางเอง / ไม่มีลิงก์ = ใบงานของระบบ', () => {
  const env = setup();
  const pick = env.g('pickTrackUrl_');
  assert.strictEqual(pick('100', JSON.stringify(['https://joyfix.example/app/', 'https://x.example/style.css'])), '');
  env.props.trackTpl = 'https://joyfix.example/track?job={no}';
  assert.strictEqual(pick('100', '[]'), 'https://joyfix.example/track?job=100');
  delete env.props.trackTpl;
  env.g('doPost')({ parameter: { token: 'staff1', text: DETAIL('200', '0800000000', 'รอซ่อม') } });
  const saved = env.g('doPost')({ parameter: { token: 'staff1', action: 'line_trackurl', jobNo: '200', trackUrl: 'https://joyfix.example/s/200' } });
  assert.match(saved.html, /บันทึกลิงก์ใบงาน JoyFix แล้ว/);
  assert.strictEqual(env.g('findJob_')('200').job.trackUrl, 'https://joyfix.example/s/200');
  assert.match(env.g('doPost')({ parameter: { token: 'staff1', action: 'line_trackurl', jobNo: '200', trackUrl: 'javascript:alert(1)' } }).html, /ลิงก์ไม่ถูกต้อง/);
  const noLink = env.g('jobFlex_')({ jobNo: '300', status: 'รอซ่อม' });
  assert.strictEqual(noLink.altText, 'ใบงาน #300 สถานะ: รอซ่อม');
});

test('ใบงาน JoyFix จริง: อ่าน #เลขงาน + ลิงก์ jfix.me และผูกด้วยเบอร์ลูกค้า (ไม่สับสนกับเบอร์ร้าน)', () => {
  const env = setup();
  submitForm(env, { name: 'วิภาดา สมทอง', phone: '0812345678', symptom: 'เปิดไม่ติด', brand: 'Lenovo', model: 'IdeaPad 3' });
  const sheet = ['หจก.แกลงคอมพิวเตอร์', 'โทรศัพท์ 081-591-6749 (ฝ่ายช่าง), 094-942-4493 (หน้าร้าน)',
    'ชื่อลูกค้า วิภาดา สมทอง ที่อยู่ 99/9 โทรศัพท์ 0812345678',
    'หมายเลขงาน\tITMBCH442XPC863581 #13503\tรับงานเมื่อ\t15 DECEMBER 2569', 'ตรวจเช็คสถานะงานออนไลน์ http://jfix.me/3sgt'].join('\n');
  assert.strictEqual(env.g('parseJobText')(sheet).jobNo, '13503');
  env.fetches.length = 0;
  env.g('doPost')({ parameter: { token: 'staff1', text: sheet, links: JSON.stringify(['http://jfix.me/3sgt']), req: 'R1', bg: '1' } });
  const push = env.fetches.find(f => f.url.endsWith('/push'));
  assert.match(push.body.messages[0].text, /#13503[\s\S]*http:\/\/jfix\.me\/3sgt/);
  assert.strictEqual(env.g('findJob_')('13503').job.phone, '0812345678');
  // บุ๊กมาร์กได้ชื่อ/นามสกุลแยก + ยี่ห้อ/รุ่น
  assert.strictEqual(JSON.stringify(env.g('splitName_')('นาย สมชาย ใจดี')), '["สมชาย","ใจดี"]');
  assert.strictEqual(env.g('splitName_')('องค์การบริหารส่วนตำบลกระแสบน')[1], '');
});

test('พิมพ์ 0 / เมนู (iPad ไม่มีริชเมนู) → ได้ปุ่มเมนูในแชท', () => {
  const env = setup();
  const [m] = webhook(env, [msg('0')]);
  const labels = m[0].contents.body.contents.filter(c => c.type === 'button').map(c => c.action.label);
  assert.strictEqual(labels.join(','), '🛠️ แจ้งซ่อม,🔎 ติดตามงาน,📞 โทรหาร้าน');
  assert.strictEqual(webhook(env, [msg('เมนู')]).length, 1);
});

test('เชื่อม LINE ด้วย Channel ID + ความลับแชนแนล (ไม่ต้องเข้า LINE Developers)', () => {
  let issued = 0;
  const env = makeEnv({ quiet: true, lineReply: (url, body) => {
    if (url.endsWith('/oauth2/v3/token')) {
      issued++;
      return body.client_id === '1650000000' && body.client_secret === 'sec' ? { code: 200, body: { access_token: 'tmp' + issued, expires_in: 900 } } : { code: 400, body: {} };
    }
    if (url.endsWith('/v2/bot/info')) return { code: 200, body: { basicId: '@klaengcom', displayName: 'KlaengComputer' } };
    return { code: 200, body: {} };
  } });
  const key = env.g('adminKey_')();
  const bad = env.g('doPost')({ parameter: { admin: key, action: 'line_channel', channelId: '1650000000', channelSecret: 'wrong' } });
  assert.match(bad.html, /เชื่อมไม่ได้/);
  const ok = env.g('doPost')({ parameter: { admin: key, action: 'line_channel', channelId: '1650000000', channelSecret: 'sec' } });
  assert.match(ok.html, /✅ เชื่อม LINE OA แล้ว/);
  assert.match(ok.html, /KlaengComputer/);
  const before = issued;
  env.g('lineApi_')('get', '/v2/bot/info');
  assert.strictEqual(issued, before, 'ใช้ token เดิมจาก cache ไม่ขอใหม่ทุกครั้ง');
});

test('หน้าผู้ดูแลบอกว่าได้รับข้อความจาก LINE ล่าสุดเมื่อไร และตอบกลับสำเร็จไหม', () => {
  let replyCode = 400;
  const env = setup((url) => {
    if (url.endsWith('/v2/bot/info')) return { code: 200, body: { basicId: '@shop', displayName: 'ร้าน' } };
    if (url.endsWith('/reply')) return { code: replyCode, body: replyCode === 200 ? {} : { message: 'A message (messages[0]) in the request body is invalid' } };
    return { code: 200, body: {} };
  });
  const key = env.g('adminKey_')();
  assert.match(env.g('doGet')({ parameter: { admin: key } }).html, /ยังไม่เคยได้รับข้อความจาก LINE/);
  webhook(env, [msg('แจ้งซ่อม')]);
  assert.match(env.g('doGet')({ parameter: { admin: key } }).html, /message:text[\s\S]*❌ 400 A message/);
  replyCode = 200;
  webhook(env, [msg('แจ้งซ่อม')]);
  assert.match(env.g('doGet')({ parameter: { admin: key } }).html, /ตอบกลับ: ✅ สำเร็จ/);
});

test('ปุ่มเมนูที่ส่งข้อความมีอีโมจิ/คำต่อท้าย ก็ได้การ์ดแจ้งซ่อม และหน้าผู้ดูแลโชว์ข้อความที่ไม่รู้จัก', () => {
  const env = setup();
  const isCmd = env.g('isCommand_'), kw = env.g('LINE_CONFIG').requestKeywords;
  for (const t of ['แจ้งซ่อม', 'เเจ้งซ่อม', '🛠️ แจ้งซ่อม', 'แจ้ง ซ่อม', 'แจ้งซ่อมครับ', 'แจ้งงานซ่อม']) assert.ok(isCmd(t, kw), t);
  for (const t of ['สวัสดีครับ', 'อยากถามว่าเครื่องที่แจ้งซ่อมไว้เมื่อวานเสร็จหรือยังครับ']) assert.ok(!isCmd(t, kw), t);
  assert.ok(isCmd('📋 ติดตามงาน', env.g('LINE_CONFIG').trackKeywords));
  const key = env.g('adminKey_')();
  webhook(env, [msg('ส่งซ่อม')]);
  assert.match(env.g('doGet')({ parameter: { admin: key } }).html, /ข้อความที่ได้รับ: <b>“ส่งซ่อม”/);
});

test('โหมด standby (ไม่มี replyToken): ส่งการ์ดแจ้งซ่อมด้วย push แทน', () => {
  const env = setup();
  const ev = msg('แจ้งซ่อม');
  delete ev.replyToken; ev.mode = 'standby';
  webhook(env, [ev]);
  const push = env.fetches.filter(f => f.url.endsWith('/v2/bot/message/push'));
  assert.equal(push.length, 1);
  assert.match(JSON.stringify(push[0].body), /กรอกแบบฟอร์มแจ้งซ่อม/);
  const key = env.g('adminKey_')();
  assert.match(env.g('doGet')({ parameter: { admin: key } }).html, /✅ สำเร็จ \(ส่งแบบ push/);
});
