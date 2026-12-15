/**
 * JoyFix → LINE OA (ออกแบบให้ใช้แพ็กเกจฟรีของ LINE ได้)
 *
 *   1. ส่งใบงาน: พนักงานกดบุ๊กมาร์ก "LINE ลูกค้า" → ได้ QR ให้ลูกค้าสแกน → ลูกค้ากดส่ง
 *      ระบบตอบกลับด้วยใบงาน (ข้อความตอบกลับ = ฟรี ไม่นับโควตา)
 *   2. แจ้งงานเสร็จ: หน้าเดียวกัน กด "แจ้งลูกค้าว่างานเสร็จ" → ส่งข้อความหาลูกค้า (นับโควตา 1 ข้อความต่อคน)
 *   3. ติดตามงาน: ลูกค้ากดเมนู "ติดตามงาน" ใน LINE → ระบบตอบสถานะ (ข้อความตอบกลับ = ฟรี)
 *
 * กันเสียเงิน: ส่งข้อความแจ้งงานเสร็จได้ไม่เกิน LINE_CONFIG.maxPushPerMonth ต่อเดือน
 * และไม่เกินโควตาที่เหลือของบัญชี ถ้าโควตาหมด ระบบไม่ส่ง (ลูกค้ายังกดเมนูดูสถานะเองได้)
 *
 * ข้อมูลงานและการผูก LINE เก็บใน Google Sheet "JoyFix LINE" ในไดรฟ์ของบัญชีกลาง (สร้างให้เอง)
 */

const LINE_CONFIG = {
  // จำนวนข้อความแจ้งงานเสร็จสูงสุดต่อเดือน (แพ็กเกจฟรีของ LINE ไทย = 300)
  maxPushPerMonth: 300,

  // คำที่ปุ่มเมนู "ติดตามงาน" ส่งมา (ตั้งในริชเมนูของ LINE OA ให้ตรงกัน)
  trackKeywords: ['ติดตามงาน', 'สถานะงาน'],

  // ข้อความแจ้งงานเสร็จ ({no} {type} {fee} แทนด้วยข้อมูลงาน)
  doneMessage: '✅ งาน #{no} {type} ซ่อมเสร็จแล้ว พร้อมรับเครื่องครับ{fee}\nกดเมนู "ติดตามงาน" เพื่อดูรายละเอียดได้ตลอดครับ',

  // สถานะที่แสดงให้ลูกค้าเมื่อพนักงานกดแจ้งงานเสร็จ
  doneStatus: 'ซ่อมเสร็จแล้ว พร้อมรับเครื่อง',
};

// ---------------------------------------------------------------------------
// ผู้ดูแล: รันใน script.google.com
// ---------------------------------------------------------------------------

/** รันครั้งแรกเพื่ออนุญาตสิทธิ์ (Sheet + เชื่อมต่อ LINE) แล้วดูสถานะใน log */
function lineSetup() {
  const ss = lineDb_();
  Logger.log('Google Sheet ข้อมูลงาน: ' + ss.getUrl());
  if (!lineToken_()) {
    Logger.log('ยังไม่ได้ใส่ Channel access token: เปิดหน้าจัดการพนักงาน (รัน adminLink) → ส่วน LINE OA');
    return;
  }
  const info = lineInfo_(true);
  Logger.log(info ? 'เชื่อม LINE OA แล้ว: ' + info.displayName + ' (' + info.basicId + ')' : 'token ใช้ไม่ได้');
  Logger.log('Webhook URL: ' + lineWebhookUrl_());
  const q = lineQuota_();
  if (q) Logger.log('ข้อความแจ้งงานเสร็จเดือนนี้: ใช้ ' + q.used + ' / ' + q.limit);
}

// ---------------------------------------------------------------------------
// การตั้งค่า (เก็บใน Script Properties ไม่อยู่ในโค้ด)
// ---------------------------------------------------------------------------

function lineToken_() {
  return PropertiesService.getScriptProperties().getProperty('lineToken') || '';
}

/** รหัสลับในลิงก์ webhook (Apps Script อ่าน header ลายเซ็นของ LINE ไม่ได้ จึงใช้รหัสในลิงก์แทน) */
function lineKey_() {
  const props = PropertiesService.getScriptProperties();
  let key = props.getProperty('lineKey');
  if (!key) {
    key = Utilities.getUuid().replace(/-/g, '');
    props.setProperty('lineKey', key);
  }
  return key;
}

function lineWebhookUrl_() {
  return appUrl_() + '?line=' + lineKey_();
}

function lineReady_() {
  return !!lineToken_();
}

/** ข้อมูลบัญชี OA (ชื่อ, @ไอดี) เก็บไว้ ไม่ต้องถาม LINE ทุกครั้ง */
function lineInfo_(refresh) {
  const props = PropertiesService.getScriptProperties();
  let info = JSON.parse(props.getProperty('lineInfo') || 'null');
  if (!info || refresh) {
    const r = lineApi_('get', '/v2/bot/info');
    info = r.code === 200 ? { basicId: r.json.basicId, displayName: r.json.displayName } : null;
    if (info) props.setProperty('lineInfo', JSON.stringify(info));
    else props.deleteProperty('lineInfo');
  }
  return info;
}

function lineApi_(method, path, body) {
  const opt = {
    method: method,
    headers: { Authorization: 'Bearer ' + lineToken_() },
    muteHttpExceptions: true,
  };
  if (body) {
    opt.contentType = 'application/json';
    opt.payload = JSON.stringify(body);
  }
  const res = UrlFetchApp.fetch('https://api.line.me' + path, opt);
  let json = {};
  try { json = JSON.parse(res.getContentText() || '{}'); } catch (e) { json = {}; }
  return { code: res.getResponseCode(), json: json };
}

/**
 * โควตาข้อความเดือนนี้ (ถามจาก LINE ฟรี)
 * limit = ค่าที่น้อยกว่าระหว่างโควตาของบัญชี กับ LINE_CONFIG.maxPushPerMonth
 */
function lineQuota_() {
  const q = lineApi_('get', '/v2/bot/message/quota');
  const c = lineApi_('get', '/v2/bot/message/quota/consumption');
  if (q.code !== 200 || c.code !== 200) return null;
  let limit = LINE_CONFIG.maxPushPerMonth;
  if (q.json.type === 'limited') limit = Math.min(limit, q.json.value);
  const used = c.json.totalUsage || 0;
  return { limit: limit, used: used, remaining: Math.max(0, limit - used) };
}

// ---------------------------------------------------------------------------
// ฐานข้อมูล: Google Sheet
// ---------------------------------------------------------------------------

const JOB_COLS = ['เลขที่งาน', 'ชื่อลูกค้า', 'ชนิดของงาน', 'ยี่ห้อ/รุ่น', 'อาการ/ความต้องการ', 'หมายเหตุการทำงาน',
  'ค่าบริการ', 'ชำระแล้ว', 'สถานะ JoyFix', 'รับงานเมื่อ', 'เสร็จเมื่อ', 'แจ้ง LINE เมื่อ', 'อัปเดตล่าสุด'];
const LINK_COLS = ['LINE userId', 'ชื่อ LINE', 'เลขที่งาน', 'ผูกเมื่อ'];

function lineDb_() {
  const props = PropertiesService.getScriptProperties();
  const id = props.getProperty('lineSheetId');
  let ss = null;
  if (id) { try { ss = SpreadsheetApp.openById(id); } catch (e) { ss = null; } }
  if (!ss) {
    ss = SpreadsheetApp.create('JoyFix LINE (ข้อมูลงานและลูกค้า)');
    const jobs = ss.getSheets()[0].setName('งาน');
    jobs.appendRow(JOB_COLS);
    jobs.setFrozenRows(1);
    const links = ss.insertSheet('ลูกค้า LINE');
    links.appendRow(LINK_COLS);
    links.setFrozenRows(1);
    props.setProperty('lineSheetId', ss.getId());
  }
  return ss;
}

function sheetRows_(name) {
  const sh = lineDb_().getSheetByName(name);
  const values = sh.getDataRange().getValues();
  return { sheet: sh, rows: values.slice(1).map(r => r.map(v => String(v))) };
}

/** งานใน Sheet: { row: เลขแถว, job: {...} } หรือ null */
function findJob_(jobNo) {
  const t = sheetRows_('งาน');
  for (let i = 0; i < t.rows.length; i++) {
    if (t.rows[i][0] === String(jobNo)) return { row: i + 2, job: rowToJob_(t.rows[i]) };
  }
  return null;
}

function rowToJob_(r) {
  return {
    jobNo: r[0], customer: r[1], jobType: r[2], device: r[3], request: r[4], workNote: r[5],
    fee: parseFloat(r[6]) || 0, paid: r[7] === 'ใช่', status: r[8], receivedAt: r[9],
    doneAt: r[10], notifiedAt: r[11], updatedAt: r[12],
  };
}

function jobToRow_(j) {
  return [j.jobNo, j.customer || '', j.jobType || '', j.device || '', j.request || '', j.workNote || '',
    j.fee || '', j.paid ? 'ใช่' : '', j.status || '', j.receivedAt || '', j.doneAt || '', j.notifiedAt || '', now_()];
}

/** บันทึกงาน (อัปเดตถ้ามีอยู่แล้ว) คืนค่างานที่บันทึก */
function saveJob_(job, patch) {
  const lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    const found = findJob_(job.jobNo);
    const merged = Object.assign({}, found ? found.job : {}, stripEmpty_(job), patch || {});
    const sh = lineDb_().getSheetByName('งาน');
    // เลขที่งานเก็บเป็นข้อความ (กัน Sheet ตัด 0 หน้าเลข)
    if (found) sh.getRange(found.row, 1, 1, JOB_COLS.length).setNumberFormat('@').setValues([jobToRow_(merged)]);
    else {
      sh.appendRow(jobToRow_(merged).map((v, i) => i === 0 ? "'" + v : v));
    }
    return merged;
  } finally {
    lock.releaseLock();
  }
}

function stripEmpty_(o) {
  const out = {};
  Object.keys(o).forEach(k => { if (o[k] !== '' && o[k] != null) out[k] = o[k]; });
  return out;
}

/** userId ที่ผูกกับงานนี้ */
function linksForJob_(jobNo) {
  return sheetRows_('ลูกค้า LINE').rows.filter(r => r[2] === String(jobNo)).map(r => r[0])
    .filter((v, i, a) => a.indexOf(v) === i);
}

/** เลขที่งานที่ลูกค้า LINE คนนี้ผูกไว้ ล่าสุดก่อน */
function jobsForUser_(userId) {
  return sheetRows_('ลูกค้า LINE').rows.filter(r => r[0] === userId).map(r => r[2])
    .filter((v, i, a) => a.indexOf(v) === i).reverse();
}

function addLink_(userId, name, jobNo) {
  const lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    if (linksForJob_(jobNo).indexOf(userId) !== -1) return false;
    lineDb_().getSheetByName('ลูกค้า LINE').appendRow([userId, name || '', "'" + jobNo, now_()]);
    return true;
  } finally {
    lock.releaseLock();
  }
}

// ---------------------------------------------------------------------------
// รหัสใบงาน: กันคนอื่นเดาเลขงานแล้วมาผูก LINE ดูงานของลูกค้าคนอื่น
// ---------------------------------------------------------------------------

function jobCode_(jobNo) {
  const sig = Utilities.computeHmacSha256Signature(String(jobNo), lineKey_());
  const abc = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'; // ไม่มี I O 0 1 ที่อ่านสับสน
  let s = '';
  for (let i = 0; i < 4; i++) s += abc[(sig[i] + 256) % abc.length];
  return s;
}

function linkText_(jobNo) {
  return 'ใบงาน #' + jobNo + '-' + jobCode_(jobNo);
}

/** ลิงก์เปิดแชท LINE OA พร้อมพิมพ์ข้อความ "ใบงาน #เลข-รหัส" ไว้ให้ ลูกค้ากดส่งอย่างเดียว */
function linkUrl_(jobNo) {
  const info = lineInfo_();
  if (!info) return '';
  return 'https://line.me/R/oaMessage/' + encodeURIComponent(info.basicId) + '/?' + encodeURIComponent(linkText_(jobNo));
}

// ---------------------------------------------------------------------------
// หน้าพนักงาน (มาจากบุ๊กมาร์ก "LINE ลูกค้า")
// ---------------------------------------------------------------------------

function lineStaffPage_(token, rawJob, msg, jobNo) {
  if (!lineReady_()) {
    return page_('⚠️ ยังไม่ได้เชื่อม LINE OA', '<p>ให้ผู้ดูแลใส่ Channel access token ในหน้าจัดการพนักงานก่อน</p>');
  }
  const found = !rawJob.jobNo && jobNo ? findJob_(jobNo) : null;
  const job = rawJob.jobNo ? saveJob_(fromParsed_(rawJob)) : (found ? found.job : null);
  if (!job) return page_('⚠️ ไม่พบเลขที่งาน', '<p>เปิดหน้า <b>รายละเอียดงาน</b> แล้วกดบุ๊กมาร์กอีกครั้ง</p>');

  const links = linksForJob_(job.jobNo);
  const url = linkUrl_(job.jobNo);
  const quota = lineQuota_();
  const doneBtn = '<form method="post" action="' + appUrl_() + '" target="_top">' +
    '<input type="hidden" name="token" value="' + esc_(token) + '">' +
    '<input type="hidden" name="action" value="line_done">' +
    '<input type="hidden" name="jobNo" value="' + esc_(job.jobNo) + '">' +
    (job.notifiedAt ? '<input type="hidden" name="again" value="1">' : '') +
    '<button style="font-size:20px;padding:14px 22px;background:#06c755;color:#fff;border:0;border-radius:8px"' +
    (job.notifiedAt ? ' onclick="return confirm(\'แจ้งไปแล้วเมื่อ ' + esc_(job.notifiedAt) + ' ส่งซ้ำ?\')"' : '') +
    '>✅ แจ้งลูกค้าว่างานเสร็จ</button></form>';

  return page_('💬 LINE ลูกค้า: งาน #' + esc_(job.jobNo),
    (msg ? '<p style="background:#eef;padding:8px">' + msg + '</p>' : '') +
    jobTable_(job) +
    '<h3>1. ส่งใบงานให้ลูกค้า (ฟรี)</h3>' +
    (links.length ? '<p>✅ ลูกค้าผูก LINE กับงานนี้แล้ว (' + links.length + ' คน)</p>' : '<p>ยังไม่มีลูกค้าผูก LINE กับงานนี้</p>') +
    '<p>ให้ลูกค้าสแกน QR ด้วยกล้องมือถือหรือ LINE แล้วกด <b>ส่ง</b> ระบบจะตอบกลับด้วยใบงาน</p>' +
    '<div id="qr" style="margin:8px 0"></div>' +
    '<p>หรือคัดลอกลิงก์นี้ส่งให้ลูกค้าทาง SMS:</p>' +
    '<input value="' + esc_(url) + '" readonly onclick="this.select()" style="width:70%"> ' +
    '<button onclick="copy(this.previousElementSibling)">คัดลอก</button>' +
    '<h3>2. งานเสร็จแล้ว</h3>' + doneBtn +
    (job.notifiedAt ? '<p>แจ้งลูกค้าไปแล้วเมื่อ ' + esc_(job.notifiedAt) + '</p>' : '') +
    (quota ? '<p style="color:#666">ข้อความแจ้งงานเสร็จเดือนนี้: ใช้ไป ' + quota.used + ' / ' + quota.limit +
      ' (แพ็กเกจฟรี ไม่เสียเงิน)</p>' : '') +
    '<p style="color:#888">ปิดแท็บนี้ได้เลย</p>' +
    copyScript_() + qrScript_(url));
}

/** ปุ่มบนหน้าพนักงาน: action=line_done (แจ้งงานเสร็จ) / line_page (กลับไปหน้า QR) */
function lineStaffAction_(p) {
  if (!getUsers_()[p.token]) return page_('❌ บุ๊กมาร์กนี้ใช้ไม่ได้แล้ว', '<p>ขอลิงก์ตั้งค่าใหม่จากผู้ดูแลร้าน</p>');
  if (p.action === 'line_page') return lineStaffPage_(p.token, {}, '', p.jobNo);
  return lineDone_(p);
}

function lineDone_(p) {
  if (!getUsers_()[p.token]) return page_('❌ บุ๊กมาร์กนี้ใช้ไม่ได้แล้ว', '<p>ขอลิงก์ตั้งค่าใหม่จากผู้ดูแลร้าน</p>');
  const found = findJob_(p.jobNo);
  if (!found) return page_('⚠️ ไม่พบงาน #' + esc_(p.jobNo), '<p>กดบุ๊กมาร์ก "LINE ลูกค้า" ที่หน้างานก่อน</p>');
  let job = found.job;
  if (job.notifiedAt && p.again !== '1') {
    return lineStaffPage_(p.token, {}, 'แจ้งลูกค้าไปแล้วเมื่อ ' + esc_(job.notifiedAt), job.jobNo);
  }

  job = saveJob_(job, { doneAt: job.doneAt || now_(), status: LINE_CONFIG.doneStatus });
  const users = linksForJob_(job.jobNo);
  const back = '<form method="post" action="' + appUrl_() + '" target="_top">' +
    '<input type="hidden" name="token" value="' + esc_(p.token) + '"><input type="hidden" name="action" value="line_page">' +
    '<input type="hidden" name="jobNo" value="' + esc_(job.jobNo) + '"><button>กลับไปหน้า QR ของงานนี้</button></form>';

  if (!users.length) {
    return page_('⚠️ งาน #' + esc_(job.jobNo) + ': ลูกค้ายังไม่ได้ผูก LINE',
      '<p>บันทึกว่างานเสร็จแล้ว แต่ส่งข้อความไม่ได้เพราะลูกค้ายังไม่ได้สแกน QR ใบงาน</p>' +
      '<p>ถ้าลูกค้าสแกนภายหลัง แล้วกดเมนู "ติดตามงาน" จะเห็นว่างานเสร็จแล้ว</p>' + back);
  }
  const quota = lineQuota_();
  if (!quota) return page_('❌ ติดต่อ LINE ไม่ได้', '<p>ลองใหม่อีกครั้ง หรือให้ผู้ดูแลเช็ก token</p>' + back);
  if (quota.remaining < users.length) {
    return page_('⚠️ โควตาข้อความฟรีเดือนนี้หมดแล้ว (' + quota.used + ' / ' + quota.limit + ')',
      '<p>ไม่ได้ส่ง เพื่อไม่ให้เสียเงิน บันทึกว่างานเสร็จแล้ว ลูกค้ากดเมนู "ติดตามงาน" ใน LINE แล้วจะเห็นสถานะเอง (ฟรี)</p>' + back);
  }

  const text = fill_(LINE_CONFIG.doneMessage, job);
  let ok = 0;
  const errors = [];
  users.forEach(id => {
    const r = lineApi_('post', '/v2/bot/message/push', { to: id, messages: [{ type: 'text', text: text }] });
    if (r.code === 200) ok++;
    else errors.push(r.code + ' ' + (r.json.message || ''));
  });
  if (ok) job = saveJob_(job, { notifiedAt: now_() });
  return page_(ok ? '✅ แจ้งลูกค้าแล้ว: งาน #' + esc_(job.jobNo) : '❌ ส่งไม่สำเร็จ',
    '<p>ส่งสำเร็จ ' + ok + ' / ' + users.length + ' คน</p>' +
    (errors.length ? '<p style="color:#a00">' + esc_(errors.join(', ')) +
      ' (ถ้าลูกค้าบล็อก LINE OA จะส่งไม่ได้)</p>' : '') +
    '<p style="background:#f4f4f4;padding:8px;white-space:pre-wrap">' + esc_(text) + '</p>' + back);
}

/** แปลงงานที่อ่านจากหน้า JoyFix เป็นข้อมูลที่เก็บใน Sheet */
function fromParsed_(j) {
  const device = [j.brand, j.model].filter(Boolean).join(' ');
  return {
    jobNo: j.jobNo, customer: j.customer, jobType: String(j.jobType || '').replace(/\s*\(.*$/, ''),
    device: device, request: j.request, workNote: j.workNote, fee: j.fee || '', paid: !!j.paid,
    status: j.status, receivedAt: j.receivedAt,
  };
}

function jobTable_(job) {
  const row = (k, v) => v ? '<tr><th>' + k + '</th><td>' + esc_(v) + '</td></tr>' : '';
  return '<table>' + row('เลขที่งาน', job.jobNo) + row('ชื่อลูกค้า', job.customer) + row('ชนิดของงาน', job.jobType) +
    row('ยี่ห้อ/รุ่น', job.device) + row('อาการ', job.request) + row('สถานะ', job.status) +
    row('ค่าบริการ', feeText_(job)) + '</table>';
}

function qrScript_(url) {
  if (!url) return '';
  return '<script src="https://cdn.jsdelivr.net/npm/qrcode-generator@1.4.4/qrcode.min.js"></script>' +
    '<script>try{var q=qrcode(0,"M");q.addData(' + JSON.stringify(url) + ');q.make();' +
    'document.getElementById("qr").innerHTML=q.createImgTag(6,12);}catch(e){}</script>';
}

// ---------------------------------------------------------------------------
// Webhook: ข้อความจากลูกค้าใน LINE (ตอบกลับทั้งหมด = ฟรี ไม่นับโควตา)
// ---------------------------------------------------------------------------

function lineWebhook_(e) {
  let body = {};
  try { body = JSON.parse(e.postData.contents || '{}'); } catch (err) { body = {}; }
  (body.events || []).forEach(ev => {
    try { lineEvent_(ev); } catch (err) { console.error(err); }
  });
  return ContentService.createTextOutput('OK');
}

function lineEvent_(ev) {
  if (ev.type !== 'message' || !ev.message || ev.message.type !== 'text' || !ev.replyToken) return;
  if (!ev.source || !ev.source.userId) return;
  const text = String(ev.message.text).trim();
  const userId = ev.source.userId;

  const m = text.match(/ใบงาน\s*#?\s*(\d{3,7})\s*-\s*([A-Za-z0-9]{4})/);
  if (m) return lineReply_(ev.replyToken, claimJob_(userId, m[1], m[2].toUpperCase()));

  const plain = text.replace(/\s+/g, '');
  if (LINE_CONFIG.trackKeywords.some(k => plain === k.replace(/\s+/g, ''))) {
    return lineReply_(ev.replyToken, trackMessages_(userId));
  }
  // ข้อความอื่น: ไม่ตอบ ให้พนักงานคุยเองในแชท
}

function claimJob_(userId, jobNo, code) {
  if (code !== jobCode_(jobNo)) {
    return [textMsg_('รหัสใบงานไม่ถูกต้องครับ กรุณาสแกน QR จากร้านอีกครั้ง')];
  }
  const found = findJob_(jobNo);
  if (!found) return [textMsg_('ไม่พบใบงาน #' + jobNo + ' ครับ กรุณาติดต่อร้าน')];
  let name = '';
  const prof = lineApi_('get', '/v2/bot/profile/' + encodeURIComponent(userId));
  if (prof.code === 200) name = prof.json.displayName || '';
  addLink_(userId, name, jobNo);
  return [jobFlex_(found.job),
    textMsg_('บันทึกใบงานไว้ใน LINE นี้แล้วครับ เมื่อซ่อมเสร็จร้านจะแจ้งทางนี้\nดูสถานะได้ตลอดที่เมนู "ติดตามงาน"')];
}

function trackMessages_(userId) {
  const nos = jobsForUser_(userId);
  if (!nos.length) {
    return [textMsg_('ยังไม่มีงานที่ผูกกับ LINE นี้ครับ\nสแกน QR บนใบรับงานจากร้าน หรือทักแชทสอบถามพนักงานได้เลยครับ')];
  }
  const jobs = nos.map(n => (findJob_(n) || {}).job).filter(Boolean).slice(0, 10);
  if (jobs.length === 1) return [jobFlex_(jobs[0])];
  return [{
    type: 'flex', altText: 'สถานะงานของคุณ ' + jobs.length + ' งาน',
    contents: { type: 'carousel', contents: jobs.map(j => jobFlex_(j).contents) },
  }];
}

function lineReply_(replyToken, messages) {
  lineApi_('post', '/v2/bot/message/reply', { replyToken: replyToken, messages: messages.slice(0, 5) });
}

function textMsg_(text) {
  return { type: 'text', text: text };
}

/** ใบงานแบบการ์ด (Flex Message) */
function jobFlex_(job) {
  const done = !!job.doneAt;
  const status = done ? LINE_CONFIG.doneStatus : (job.status || 'รับงานแล้ว');
  const row = (k, v) => v ? {
    type: 'box', layout: 'baseline', spacing: 'sm', contents: [
      { type: 'text', text: k, size: 'sm', color: '#888888', flex: 3 },
      { type: 'text', text: String(v).slice(0, 300), size: 'sm', wrap: true, flex: 7 },
    ],
  } : null;
  const shop = (lineInfo_() || {}).displayName || 'ร้าน';
  return {
    type: 'flex',
    altText: 'ใบงาน #' + job.jobNo + ' สถานะ: ' + status,
    contents: {
      type: 'bubble',
      header: {
        type: 'box', layout: 'vertical', backgroundColor: done ? '#06C755' : '#1A73E8', contents: [
          { type: 'text', text: shop, size: 'xs', color: '#FFFFFF' },
          { type: 'text', text: 'ใบงาน #' + job.jobNo, size: 'xl', weight: 'bold', color: '#FFFFFF' },
        ],
      },
      body: {
        type: 'box', layout: 'vertical', spacing: 'sm', contents: [
          { type: 'text', text: (done ? '✅ ' : '🔧 ') + status, weight: 'bold', wrap: true,
            color: done ? '#06C755' : '#1A73E8' },
          { type: 'separator', margin: 'md' },
          row('ลูกค้า', job.customer),
          row('ชนิดงาน', job.jobType),
          row('ยี่ห้อ/รุ่น', job.device),
          row('อาการ', job.request),
          row('ค่าบริการ', feeText_(job)),
          row('รับงานเมื่อ', job.receivedAt),
          row('เสร็จเมื่อ', job.doneAt),
        ].filter(Boolean),
      },
    },
  };
}

// ---------------------------------------------------------------------------
// ตัวช่วย
// ---------------------------------------------------------------------------

function feeText_(job) {
  return job.fee ? fmtMoney_(job.fee) + ' บาท' + (job.paid ? ' (ชำระแล้ว)' : '') : '';
}

function fill_(tpl, job) {
  return tpl.replace('{no}', job.jobNo).replace('{type}', job.jobType || '')
    .replace('{fee}', job.fee ? '\nค่าบริการ ' + feeText_(job) : '').replace(/ +/g, ' ');
}

function now_() {
  return Utilities.formatDate(new Date(), Session.getScriptTimeZone(), 'd/M/yyyy HH:mm');
}
