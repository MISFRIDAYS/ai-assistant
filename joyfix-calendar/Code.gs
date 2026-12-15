/**
 * JoyFix → Google Calendar
 * อ่านอีเมลแจ้งงานจาก JoyFix ใน Gmail แล้วสร้างนัดใน Google Calendar ให้อัตโนมัติ
 *
 * วิธีใช้ (ดูรายละเอียดใน README.md):
 *   1. วางโค้ดนี้ใน script.google.com (โปรเจกต์ใหม่)
 *   2. แก้ CONFIG ด้านล่างให้ตรงกับอีเมลของ JoyFix
 *   3. รันฟังก์ชัน testWithLatestEmail ดูว่าอ่านค่าถูกไหม
 *   4. รันฟังก์ชัน setup ครั้งเดียว ระบบจะเช็กอีเมลให้ทุก 10 นาที
 */

const CONFIG = {
  // คำค้นหาอีเมลของ JoyFix ใน Gmail (ใช้รูปแบบเดียวกับช่องค้นหาของ Gmail)
  // ถ้ารู้อีเมลผู้ส่งแน่นอน ให้ใส่เช่น 'from:noreply@joyfix.co'
  gmailQuery: '(from:joyfix.net OR from:joyfix) newer_than:14d',

  // ปฏิทินที่จะลงนัด: 'primary' = ปฏิทินหลัก หรือใส่ Calendar ID ของปฏิทินอื่น
  calendarId: 'primary',

  // ถ้าอีเมลไม่บอกเวลาจบ ให้ตั้งนัดยาวกี่นาที
  defaultDurationMinutes: 60,

  // ถ้าอีเมลบอกวันแต่ไม่บอกเวลา: true = ลงเป็นนัดทั้งวัน, false = ข้ามและติดป้าย "ต้องตรวจ"
  allDayIfNoTime: true,

  // แจ้งเตือนก่อนนัดกี่นาที (ใส่ได้หลายค่า เช่น [60, 1440] = 1 ชม. และ 1 วันก่อน)
  reminderMinutes: [60],

  // ป้าย Gmail ที่ใช้ทำเครื่องหมาย
  labelDone: 'JoyFix/ลงปฏิทินแล้ว',
  labelReview: 'JoyFix/ต้องตรวจ',

  timeZone: 'Asia/Bangkok',
};

// ---------------------------------------------------------------------------
// ส่วนที่รันอัตโนมัติ
// ---------------------------------------------------------------------------

/** ติดตั้งตัวตั้งเวลาให้รัน processJoyFixEmails ทุก 10 นาที (รันครั้งเดียว) */
function setup() {
  ScriptApp.getProjectTriggers()
    .filter(t => t.getHandlerFunction() === 'processJoyFixEmails')
    .forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('processJoyFixEmails').timeBased().everyMinutes(10).create();
  getOrCreateLabel_(CONFIG.labelDone);
  getOrCreateLabel_(CONFIG.labelReview);
  processJoyFixEmails();
  Logger.log('ติดตั้งเรียบร้อย ระบบจะเช็กอีเมล JoyFix ทุก 10 นาที');
}

/** หยุดการทำงานอัตโนมัติ */
function stopAutomation() {
  ScriptApp.getProjectTriggers()
    .filter(t => t.getHandlerFunction() === 'processJoyFixEmails')
    .forEach(t => ScriptApp.deleteTrigger(t));
  Logger.log('หยุดการทำงานอัตโนมัติแล้ว');
}

function processJoyFixEmails() {
  const props = PropertiesService.getScriptProperties();
  const done = new Set(JSON.parse(props.getProperty('doneIds') || '[]'));
  const calendar = CalendarApp.getCalendarById(CONFIG.calendarId) || CalendarApp.getDefaultCalendar();
  const labelDone = getOrCreateLabel_(CONFIG.labelDone);
  const labelReview = getOrCreateLabel_(CONFIG.labelReview);

  const threads = GmailApp.search(CONFIG.gmailQuery, 0, 50);
  threads.forEach(thread => {
    thread.getMessages().forEach(msg => {
      const id = msg.getId();
      if (done.has(id)) return;

      const job = parseJobEmail(msg.getSubject(), msg.getPlainBody(), msg.getDate());
      if (!job.start) {
        thread.addLabel(labelReview);
        Logger.log('อ่านวันที่ไม่ได้: ' + msg.getSubject());
      } else {
        createEvent_(calendar, job, thread.getId());
        thread.addLabel(labelDone);
        Logger.log('ลงปฏิทินแล้ว: ' + job.title + ' @ ' + job.start);
      }
      done.add(id);
    });
  });

  // เก็บรายการอีเมลที่ทำแล้วไว้ไม่ให้ลงซ้ำ (เก็บล่าสุด 1000 รายการ)
  props.setProperty('doneIds', JSON.stringify(Array.from(done).slice(-1000)));
}

/** ทดสอบ: อ่านอีเมล JoyFix ล่าสุดแล้วแสดงค่าที่อ่านได้ โดยยังไม่ลงปฏิทิน */
function testWithLatestEmail() {
  const threads = GmailApp.search(CONFIG.gmailQuery, 0, 1);
  if (!threads.length) {
    Logger.log('ไม่พบอีเมลที่ตรงกับ: ' + CONFIG.gmailQuery);
    return;
  }
  const msg = threads[0].getMessages().pop();
  Logger.log('หัวข้อ: ' + msg.getSubject());
  Logger.log(JSON.stringify(parseJobEmail(msg.getSubject(), msg.getPlainBody(), msg.getDate()), null, 2));
}

function createEvent_(calendar, job, threadId) {
  const lines = [];
  if (job.jobNo) lines.push('เลขที่งาน: ' + job.jobNo);
  if (job.customer) lines.push('ลูกค้า: ' + job.customer);
  if (job.phone) lines.push('โทร: ' + job.phone);
  if (job.address) lines.push('ที่อยู่: ' + job.address);
  if (job.detail) lines.push('รายละเอียด: ' + job.detail);
  lines.push('', 'อีเมลต้นฉบับ: https://mail.google.com/mail/u/0/#all/' + threadId);
  const options = { description: lines.join('\n'), location: job.address || '' };

  const event = job.allDay
    ? calendar.createAllDayEvent(job.title, job.start, options)
    : calendar.createEvent(job.title, job.start, job.end, options);
  event.removeAllReminders();
  CONFIG.reminderMinutes.forEach(m => event.addPopupReminder(m));
}

function getOrCreateLabel_(name) {
  return GmailApp.getUserLabelByName(name) || GmailApp.createLabel(name);
}

// ---------------------------------------------------------------------------
// ส่วนอ่านข้อมูลจากอีเมล (แก้คำค้นตรงนี้ถ้าอีเมล JoyFix ใช้คำอื่น)
// ---------------------------------------------------------------------------

const FIELD_LABELS = {
  jobNo: ['เลขที่งาน', 'หมายเลขงาน', 'รหัสงาน', 'เลขงาน', 'Job No', 'Job ID', 'Job #', 'Order No', 'Ticket'],
  customer: ['ชื่อลูกค้า', 'ลูกค้า', 'ผู้ติดต่อ', 'Customer', 'Name'],
  phone: ['เบอร์โทรศัพท์', 'เบอร์โทร', 'โทรศัพท์', 'โทร', 'Phone', 'Tel'],
  address: ['ที่อยู่', 'สถานที่', 'สถานที่ซ่อม', 'Address', 'Location'],
  detail: ['รายละเอียดงาน', 'รายละเอียด', 'อาการ', 'ปัญหา', 'ประเภทงาน', 'บริการ', 'Detail', 'Description', 'Service'],
  date: ['วันที่นัดหมาย', 'วันนัดหมาย', 'วันที่นัด', 'วันนัด', 'นัดหมาย', 'วันที่เข้างาน', 'วันที่ให้บริการ', 'วันที่', 'Date', 'Appointment'],
  time: ['เวลานัดหมาย', 'เวลานัด', 'เวลาเข้างาน', 'เวลา', 'Time'],
};

const TH_MONTHS = [
  ['มกราคม', 'ม.ค.'], ['กุมภาพันธ์', 'ก.พ.'], ['มีนาคม', 'มี.ค.'], ['เมษายน', 'เม.ย.'],
  ['พฤษภาคม', 'พ.ค.'], ['มิถุนายน', 'มิ.ย.'], ['กรกฎาคม', 'ก.ค.'], ['สิงหาคม', 'ส.ค.'],
  ['กันยายน', 'ก.ย.'], ['ตุลาคม', 'ต.ค.'], ['พฤศจิกายน', 'พ.ย.'], ['ธันวาคม', 'ธ.ค.'],
];
const EN_MONTHS = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];

/**
 * อ่านอีเมลหนึ่งฉบับ คืนค่า { title, start, end, allDay, jobNo, customer, phone, address, detail }
 * start = null ถ้าหาวันที่นัดไม่เจอ
 */
function parseJobEmail(subject, body, receivedAt) {
  const text = String(body || '').replace(/\r/g, '').replace(/ /g, ' ');
  const job = {
    jobNo: findField_(text, FIELD_LABELS.jobNo),
    customer: findField_(text, FIELD_LABELS.customer),
    phone: findField_(text, FIELD_LABELS.phone),
    address: findField_(text, FIELD_LABELS.address),
    detail: findField_(text, FIELD_LABELS.detail),
  };

  // หาวันที่: บรรทัดที่มีคำว่า "วันที่นัด" ฯลฯ ก่อน ถ้าไม่มีค่อยหาทั้งอีเมล แล้วหัวข้ออีเมล
  const dateLine = findField_(text, FIELD_LABELS.date);
  const ref = receivedAt || new Date();
  const date = findDate_(dateLine || '', ref) || findDate_(text, ref) || findDate_(subject || '', ref);

  // หาเวลา: บรรทัด "เวลา" ก่อน แล้วค่อยดูในบรรทัดวันที่ แล้วทั้งอีเมล (ตัดวันที่ออกก่อนจะได้ไม่สับสน)
  const timeLine = findField_(text, FIELD_LABELS.time);
  const time = findTime_(timeLine || '') || findTime_(stripDates_(dateLine || '')) || findTime_(stripDates_(text));

  if (date) {
    if (time) {
      job.start = new Date(date.y, date.m, date.d, time.h1, time.m1);
      job.end = time.h2 != null
        ? new Date(date.y, date.m, date.d, time.h2, time.m2)
        : new Date(job.start.getTime() + CONFIG.defaultDurationMinutes * 60000);
      if (job.end <= job.start) job.end = new Date(job.start.getTime() + CONFIG.defaultDurationMinutes * 60000);
      job.allDay = false;
    } else if (CONFIG.allDayIfNoTime) {
      job.start = new Date(date.y, date.m, date.d);
      job.allDay = true;
    }
  }
  if (!job.start) job.start = null;

  const who = [job.jobNo, job.customer].filter(Boolean).join(' ');
  job.title = 'JoyFix: ' + (who || job.detail || String(subject || 'งานใหม่').trim());
  return job;
}

/** หาค่าหลังคำนำหน้า เช่น "ที่อยู่: 123 ถนน..." หรือ "ที่อยู่" แล้วค่าอยู่บรรทัดถัดไป */
function findField_(text, labels) {
  const lines = text.split('\n').map(s => s.trim());
  for (const label of labels) {
    const re = new RegExp('^[\\-*•\\s]*' + escapeRe_(label) + '(?:\\s*[:：\\-]\\s*|\\s+|$)(.*)$', 'i');
    for (let i = 0; i < lines.length; i++) {
      const m = lines[i].match(re);
      if (!m) continue;
      let v = m[1].trim();
      if (!v && i + 1 < lines.length) v = lines[i + 1];
      if (v) return v.replace(/\s+/g, ' ').trim();
    }
  }
  return '';
}

function findDate_(s, ref) {
  if (!s) return null;
  let m;
  // 2026-12-20
  if ((m = s.match(/(\d{4})-(\d{1,2})-(\d{1,2})/))) return mkDate_(+m[3], +m[2] - 1, +m[1], ref);
  // 20/12/2569, 20/12/26, 20-12-2026, 20.12.2569
  if ((m = s.match(/(\d{1,2})[\/.\-](\d{1,2})[\/.\-](\d{2,4})/))) return mkDate_(+m[1], +m[2] - 1, +m[3], ref);
  // 20 ธันวาคม 2569 / 20 ธ.ค. 69 / 20 ธ.ค.
  for (let i = 0; i < 12; i++) {
    for (const name of TH_MONTHS[i]) {
      const re = new RegExp('(\\d{1,2})\\s*' + escapeRe_(name) + '\\s*(?:พ\\.ศ\\.\\s*)?(\\d{2,4})?');
      if ((m = s.match(re))) return mkDate_(+m[1], i, m[2] ? +m[2] : null, ref);
    }
  }
  // 20 Dec 2026 / Dec 20, 2026
  const en = EN_MONTHS.join('|');
  if ((m = s.match(new RegExp('(\\d{1,2})\\s+(' + en + ')[a-z]*\\.?,?\\s*(\\d{4})?', 'i'))))
    return mkDate_(+m[1], EN_MONTHS.indexOf(m[2].toLowerCase().slice(0, 3)), m[3] ? +m[3] : null, ref);
  if ((m = s.match(new RegExp('(' + en + ')[a-z]*\\.?\\s+(\\d{1,2}),?\\s*(\\d{4})?', 'i'))))
    return mkDate_(+m[2], EN_MONTHS.indexOf(m[1].toLowerCase().slice(0, 3)), m[3] ? +m[3] : null, ref);
  return null;
}

function mkDate_(d, mo, y, ref) {
  if (y == null) {
    // ไม่บอกปี: ใช้ปีนี้ ถ้าวันนั้นผ่านไปนานแล้วให้เป็นปีหน้า
    y = ref.getFullYear();
    if (new Date(y, mo, d) < new Date(ref.getTime() - 60 * 86400000)) y++;
  } else if (y < 100) {
    y = y >= 60 ? 2500 + y - 543 : 2000 + y; // 69 = พ.ศ. 2569, 26 = ค.ศ. 2026
  } else if (y > 2400) {
    y -= 543; // พ.ศ. → ค.ศ.
  }
  if (mo < 0 || mo > 11 || d < 1 || d > 31) return null;
  return { y: y, m: mo, d: d };
}

function findTime_(s) {
  if (!s) return null;
  const m = s.match(/(\d{1,2})[:.](\d{2})\s*(?:น\.?|นาฬิกา)?(?:\s*(?:-|–|ถึง|to)\s*(\d{1,2})[:.](\d{2}))?/);
  if (!m || +m[1] > 23 || +m[2] > 59) return null;
  const t = { h1: +m[1], m1: +m[2] };
  if (m[3] != null && +m[3] <= 23 && +m[4] <= 59) { t.h2 = +m[3]; t.m2 = +m[4]; }
  return t;
}

function stripDates_(s) {
  return s
    .replace(/\d{4}-\d{1,2}-\d{1,2}/g, ' ')
    .replace(/\d{1,2}[\/.\-]\d{1,2}[\/.\-]\d{2,4}/g, ' ');
}

function escapeRe_(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}
