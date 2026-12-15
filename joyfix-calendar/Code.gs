/**
 * JoyFix → Google Calendar
 *
 * อีเมลจาก JoyFix มีลิงก์สั้น (เช่น http://jfix.me/xxxx) ที่พาไปหน้า "ตรวจสอบสถานะงาน"
 * สคริปต์นี้จะ:
 *   1. หาลิงก์ JoyFix ในอีเมลใหม่ แล้วจำงานนั้นไว้ติดตาม
 *   2. เปิดหน้าสถานะงานเป็นระยะ ๆ อ่าน เลขที่งาน ลูกค้า ชนิดงาน วันนัดหมาย ผู้ทำงาน รายการ/ราคา
 *   3. ลงปฏิทินเฉพาะงานที่มีชื่อเรา (myNames) ในช่อง ผู้เริ่มต้นงาน / ผู้ดำเนินการเสร็จ / ผู้ปิดงาน
 *      งานที่ยังไม่มีใครรับ จะรอเช็กใหม่จนกว่าจะมีชื่อคนทำ
 *
 * วิธีใช้: วางโค้ดใน script.google.com → รัน testWithLatestEmail → รัน setup (ครั้งเดียว)
 */

const CONFIG = {
  // คำค้นหาอีเมล JoyFix ใน Gmail (อีเมลที่มีลิงก์ jfix.me)
  gmailQuery: '(jfix.me OR "public.repair.status") newer_than:14d',

  // ชื่อเราใน JoyFix (ใส่ได้หลายชื่อ เช่น ['ยศกร', 'โอ๊ต'])
  myNames: ['ยศกร'],

  // ช่องบนหน้าสถานะงานที่บอกว่าใครทำงานนี้ ถ้ามีชื่อเราในช่องใดช่องหนึ่ง = งานของเรา
  // ("ผู้รับงาน" คือคนรับงานหน้าร้าน ไม่นับ ถ้าอยากนับด้วยให้เพิ่ม 'ผู้รับงาน')
  workerFields: ['ผู้เริ่มต้นงาน', 'ผู้ดำเนินการเสร็จ', 'ผู้ปิดงาน'],

  // ปฏิทินที่จะลงนัด: 'primary' = ปฏิทินหลัก
  calendarId: 'primary',

  // แจ้งเตือนก่อนนัด (นาที) — นัดเป็นแบบทั้งวัน เช่น [720] = เที่ยงของวันก่อนหน้า
  reminderMinutes: [720],

  // เช็กหน้าสถานะของแต่ละงานซ้ำทุกกี่นาที และติดตามนานสุดกี่วัน
  recheckMinutes: 30,
  trackDays: 30,

  labelSeen: 'JoyFix/อ่านแล้ว',
};

// ---------------------------------------------------------------------------
// ปุ่มที่ใช้ (เลือกชื่อฟังก์ชันแล้วกด "เรียกใช้")
// ---------------------------------------------------------------------------

/** รันครั้งเดียว: ตั้งให้ทำงานเองทุก 15 นาที */
function setup() {
  ScriptApp.getProjectTriggers().forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('processJoyFix').timeBased().everyMinutes(15).create();
  processJoyFix();
  Logger.log('ติดตั้งเรียบร้อย ระบบจะทำงานเองทุก 15 นาที');
}

/** หยุดการทำงานอัตโนมัติ */
function stopAutomation() {
  ScriptApp.getProjectTriggers().forEach(t => ScriptApp.deleteTrigger(t));
  Logger.log('หยุดการทำงานอัตโนมัติแล้ว');
}

/** ทดสอบ: เปิดลิงก์จากอีเมล JoyFix ล่าสุด แสดงผลที่อ่านได้ (ยังไม่ลงปฏิทิน) */
function testWithLatestEmail() {
  const threads = GmailApp.search(CONFIG.gmailQuery, 0, 5);
  Logger.log('พบอีเมลที่มีลิงก์ JoyFix ' + threads.length + ' เธรด (แสดงล่าสุด)');
  if (!threads.length) {
    Logger.log('ไม่พบอีเมลที่ตรงกับ: ' + CONFIG.gmailQuery);
    return;
  }
  const msg = threads[0].getMessages().pop();
  Logger.log('หัวข้ออีเมล: ' + msg.getSubject());
  const links = extractLinks_(msg);
  if (!links.length) {
    Logger.log('ไม่พบลิงก์ JoyFix ในอีเมลนี้');
    return;
  }
  links.forEach(url => {
    const job = fetchJob_(url);
    Logger.log('ลิงก์: ' + url);
    if (!job) { Logger.log('เปิดหน้าสถานะงานไม่ได้'); return; }
    Logger.log('ชื่อนัด: ' + buildTitle_(job));
    Logger.log('วันนัดหมาย: ' + (job.date ? job.date.toDateString() : 'ไม่มี'));
    Logger.log('คนทำงาน: ' + (job.workers.join(', ') || 'ยังไม่มี') + ' → ' + mineText_(job));
    Logger.log('รายละเอียดในนัด:\n' + buildDescription_(job));
  });
}

/** ตรวจงานที่ติดตามอยู่ทั้งหมดทันที (ไม่ต้องรอรอบ 15 นาที) */
function recheckAllNow() {
  const props = PropertiesService.getScriptProperties();
  Object.keys(props.getProperties()).filter(k => k.indexOf('trk_') === 0).forEach(k => {
    const t = JSON.parse(props.getProperty(k));
    t.lastCheck = 0;
    props.setProperty(k, JSON.stringify(t));
  });
  processJoyFix();
}

// ---------------------------------------------------------------------------
// ส่วนที่ทำงานอัตโนมัติ
// ---------------------------------------------------------------------------

function processJoyFix() {
  const props = PropertiesService.getScriptProperties();
  const calendar = CalendarApp.getCalendarById(CONFIG.calendarId) || CalendarApp.getDefaultCalendar();

  // 1) อีเมลใหม่ → เก็บลิงก์ไว้ติดตาม
  const seen = getOrCreateLabel_(CONFIG.labelSeen);
  const threads = GmailApp.search(CONFIG.gmailQuery + ' -label:"' + CONFIG.labelSeen + '"', 0, 50);
  threads.forEach(thread => {
    thread.getMessages().forEach(msg => {
      extractLinks_(msg).forEach(url => {
        const key = 'trk_' + url.replace(/^https?:\/\//, '');
        if (!props.getProperty(key)) {
          props.setProperty(key, JSON.stringify({ url: url, since: Date.now(), lastCheck: 0 }));
          Logger.log('งานใหม่จากอีเมล: ' + url);
        }
      });
    });
    thread.addLabel(seen);
  });

  // 2) เปิดหน้าสถานะงานที่ติดตามอยู่ แล้วลง/อัปเดต/ลบนัด
  const now = Date.now();
  const all = props.getProperties();
  Object.keys(all).filter(k => k.indexOf('trk_') === 0).forEach(key => {
    const t = JSON.parse(all[key]);
    if (now - t.lastCheck < CONFIG.recheckMinutes * 60000) return;
    if (now - t.since > CONFIG.trackDays * 86400000) { props.deleteProperty(key); return; }

    const job = fetchJob_(t.url);
    t.lastCheck = now;
    if (!job || !job.jobNo) { props.setProperty(key, JSON.stringify(t)); return; }

    const result = syncEvent_(calendar, props, job, t.url);
    Logger.log(result + ': ' + buildTitle_(job) + ' | คนทำงาน: ' + (job.workers.join(', ') || '-'));

    // เลิกติดตามเมื่อ: เป็นงานคนอื่น หรือ ปิดงานแล้ว
    if (result === 'งานคนอื่น' || job.closedBy) props.deleteProperty(key);
    else props.setProperty(key, JSON.stringify(t));
  });
}

/** คืนค่า 'ลงปฏิทินแล้ว' | 'อัปเดตแล้ว' | 'งานคนอื่น' | 'รอคนรับงาน' | 'ไม่มีวันนัด' */
function syncEvent_(calendar, props, job, url) {
  const key = 'job_' + job.jobNo;
  const eventId = props.getProperty(key);
  let event = eventId ? calendar.getEventById(eventId) : null;

  if (job.mine === false) {
    if (event) event.deleteEvent();
    props.deleteProperty(key);
    return 'งานคนอื่น';
  }
  if (job.mine == null) return 'รอคนรับงาน';
  if (!job.date) return 'ไม่มีวันนัด';

  const title = buildTitle_(job);
  const description = buildDescription_(job) + '\n\nหน้าสถานะงาน: ' + url;
  if (event) {
    event.setTitle(title);
    event.setDescription(description);
    event.setAllDayDate(job.date);
    return 'อัปเดตแล้ว';
  }
  event = calendar.createAllDayEvent(title, job.date, { description: description });
  event.removeAllReminders();
  CONFIG.reminderMinutes.forEach(m => event.addPopupReminder(m));
  props.setProperty(key, event.getId());
  return 'ลงปฏิทินแล้ว';
}

// ---------------------------------------------------------------------------
// อ่านข้อมูล
// ---------------------------------------------------------------------------

function extractLinks_(msg) {
  const text = msg.getPlainBody() + '\n' + msg.getBody();
  const re = /https?:\/\/(?:jfix\.me\/[A-Za-z0-9]+|mass\.joyfix\.net\/public\.repair\.status\/ITM[A-Za-z0-9]+)/g;
  return Array.from(new Set(text.match(re) || []));
}

function fetchJob_(url) {
  try {
    const res = UrlFetchApp.fetch(url, { followRedirects: true, muteHttpExceptions: true });
    if (res.getResponseCode() !== 200) return null;
    return parseStatusPage(res.getContentText('UTF-8'));
  } catch (e) {
    Logger.log('เปิดลิงก์ไม่ได้: ' + url + ' (' + e + ')');
    return null;
  }
}

/** อ่านหน้า "ตรวจสอบสถานะงานของคุณ" ของ JoyFix */
function parseStatusPage(html) {
  const cell = label => {
    const re = new RegExp('<th[^>]*>\\s*' + escapeRe_(label) + '\\s*</th>\\s*(?:<td[^>]*>\\s*:\\s*</td>\\s*)?<td[^>]*>([\\s\\S]*?)</td>');
    const m = html.match(re);
    return m ? clean_(m[1]) : '';
  };

  const idNo = cell('รหัส/เลขที่').split('/');
  const job = {
    itm: (idNo[0] || '').trim(),
    jobNo: (idNo[1] || '').trim(),
    customer: clean_((html.match(/<strong>\s*คุณ\s*<\/strong>\s*:?([\s\S]*?)<br/) || [])[1] || ''),
    jobType: cell('ชนิดของงาน'),
    problem: cell('ลักษณะงานที่มา'),
    status: clean_((html.match(/<h4 class="text-center[^"]*">([\s\S]*?)<\/h4>/) || [])[1] || ''),
    receivedBy: cell('ผู้รับงาน'),
    closedBy: cell('ผู้ปิดงาน'),
    date: parseThaiDate_(cell('วันนัดหมาย')),
    items: [],
    total: '',
  };

  // รายการในรายงานผลการอัปเดตงาน
  const report = html.split('รายงานผลการอัปเดตงาน')[1] || '';
  const body = (report.match(/<tbody>([\s\S]*?)<\/tbody>/) || [])[1] || '';
  (body.match(/<tr[\s\S]*?<\/tr>/g) || []).forEach(row => {
    const tds = (row.match(/<td[^>]*>([\s\S]*?)<\/td>/g) || []).map(td => clean_(td));
    if (tds.length >= 4) {
      const price = tds[tds.length - 1], qty = tds[tds.length - 2], name = tds[tds.length - 3];
      job.items.push(name + (qty && qty !== '1' ? ' x' + qty : '') + ' = ' + price);
    }
  });
  job.total = clean_((report.match(/<tfoot>[\s\S]*?รวม[\s\S]*?<th[^>]*>([\s\S]*?)<\/th>\s*<\/tr>/) || [])[1] || '');

  job.workers = Array.from(new Set(CONFIG.workerFields.map(cell).filter(Boolean)));
  job.mine = job.workers.length ? job.workers.some(isMyName_) : null;
  return job;
}

function buildTitle_(job) {
  return ['JoyFix', job.jobNo ? '#' + job.jobNo : '', job.customer, job.jobType ? '· ' + job.jobType : '']
    .filter(Boolean).join(' ');
}

function buildDescription_(job) {
  const lines = [
    'เลขที่งาน: ' + (job.jobNo || '-'),
    'ชื่อลูกค้า: ' + (job.customer || '-'),
    'ชนิดของงาน: ' + (job.jobType || '-'),
    'สถานะ: ' + (job.status || '-'),
  ];
  if (job.problem) lines.push('อาการ/งานที่มา: ' + job.problem);
  if (job.items.length) {
    lines.push('', 'รายการ:');
    job.items.forEach((it, i) => lines.push((i + 1) + '. ' + it));
  }
  if (job.total) lines.push('รวม: ' + job.total + ' บาท');
  return lines.join('\n');
}

function mineText_(job) {
  return job.mine === true ? 'งานของเรา ✅ จะลงปฏิทิน'
    : job.mine === false ? 'งานคนอื่น ❌ ไม่ลงปฏิทิน'
    : 'ยังไม่มีคนรับงาน ⏳ จะเช็กใหม่ทุก ' + CONFIG.recheckMinutes + ' นาที';
}

// ---------------------------------------------------------------------------
// ตัวช่วย
// ---------------------------------------------------------------------------

const EN_MONTHS = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];
const TH_MONTHS = ['ม.ค.', 'ก.พ.', 'มี.ค.', 'เม.ย.', 'พ.ค.', 'มิ.ย.', 'ก.ค.', 'ส.ค.', 'ก.ย.', 'ต.ค.', 'พ.ย.', 'ธ.ค.'];
const TH_MONTHS_FULL = ['มกราคม', 'กุมภาพันธ์', 'มีนาคม', 'เมษายน', 'พฤษภาคม', 'มิถุนายน', 'กรกฎาคม', 'สิงหาคม', 'กันยายน', 'ตุลาคม', 'พฤศจิกายน', 'ธันวาคม'];

/** "18 DECEMBER 2569", "18 ธันวาคม 2569", "18/12/2569" → Date */
function parseThaiDate_(s) {
  if (!s) return null;
  let d, mo, y, m;
  if ((m = s.match(/(\d{1,2})\s+([A-Za-z]{3})[A-Za-z]*\.?\s+(\d{4})/))) {
    d = +m[1]; mo = EN_MONTHS.indexOf(m[2].toLowerCase()); y = +m[3];
  } else if ((m = s.match(/(\d{1,2})[\/.\-](\d{1,2})[\/.\-](\d{4})/))) {
    d = +m[1]; mo = +m[2] - 1; y = +m[3];
  } else {
    for (let i = 0; i < 12 && mo == null; i++) {
      for (const name of [TH_MONTHS_FULL[i], TH_MONTHS[i]]) {
        m = s.match(new RegExp('(\\d{1,2})\\s*' + escapeRe_(name) + '\\s*(\\d{4})'));
        if (m) { d = +m[1]; mo = i; y = +m[2]; break; }
      }
    }
  }
  if (mo == null || mo < 0) return null;
  if (y > 2400) y -= 543; // พ.ศ. → ค.ศ.
  return new Date(y, mo, d);
}

function isMyName_(value) {
  const v = String(value).replace(/\s+/g, '').toLowerCase();
  return CONFIG.myNames.some(n => n && v.indexOf(String(n).replace(/\s+/g, '').toLowerCase()) !== -1);
}

function clean_(s) {
  return String(s).replace(/<[^>]*>/g, ' ').replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&')
    .replace(/\s+/g, ' ').replace(/\s+,/g, ',').trim().replace(/^-$/, '');
}

function getOrCreateLabel_(name) {
  return GmailApp.getUserLabelByName(name) || GmailApp.createLabel(name);
}

function escapeRe_(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}
