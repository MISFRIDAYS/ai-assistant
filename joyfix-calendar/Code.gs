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

  // ลงปฏิทินเฉพาะงานที่มีชื่อเราในช่องผู้ซ่อม / มอบหมาย (ดู ASSIGNEE_LABELS ด้านล่าง)
  // ใส่ชื่อที่ใช้ใน JoyFix (ชื่อจริง หรือ ชื่อจริง+นามสกุล) ใส่ได้หลายชื่อ เช่น ['ยศกร', 'ช่างโอ๊ต']
  myNames: ['ยศกร'],

  // งานที่อีเมลไม่บอกว่ามอบหมายให้ใคร: false = ไม่ลงปฏิทิน (ติดป้าย "ต้องตรวจ" ให้ดูเอง)
  includeIfNoAssignee: false,
  labelNotMine: 'JoyFix/งานคนอื่น',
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

/** ล้างประวัติแล้วอ่านอีเมล JoyFix ใหม่ทั้งหมด (ใช้หลังแก้ CONFIG) ไม่สร้างนัดซ้ำกับงานที่ลงไว้แล้ว */
function resetAndRerun() {
  PropertiesService.getScriptProperties().deleteProperty('doneIds');
  [CONFIG.labelDone, CONFIG.labelReview, CONFIG.labelNotMine].forEach(name => {
    const label = GmailApp.getUserLabelByName(name);
    if (label) label.getThreads(0, 100).forEach(t => t.removeLabel(label));
  });
  processJoyFixEmails();
}

function processJoyFixEmails() {
  const props = PropertiesService.getScriptProperties();
  const done = new Set(JSON.parse(props.getProperty('doneIds') || '[]'));
  const calendar = CalendarApp.getCalendarById(CONFIG.calendarId) || CalendarApp.getDefaultCalendar();
  const labelDone = getOrCreateLabel_(CONFIG.labelDone);
  const labelReview = getOrCreateLabel_(CONFIG.labelReview);
  const labelNotMine = getOrCreateLabel_(CONFIG.labelNotMine);

  const threads = GmailApp.search(CONFIG.gmailQuery, 0, 50);
  Logger.log('พบอีเมล JoyFix ' + threads.length + ' เธรด');
  threads.reverse().forEach(thread => { // เก่าไปใหม่ อีเมลอัปเดตล่าสุดจะทับของเก่า
    thread.getMessages().forEach(msg => {
      const id = msg.getId();
      if (done.has(id)) return;
      const job = parseJobEmail(msg.getSubject(), msg.getPlainBody(), msg.getDate());
      const result = saveJob_(calendar, props, job, thread.getId());
      thread.addLabel(result === 'saved' ? labelDone : result === 'notMine' ? labelNotMine : labelReview);
      Logger.log(result + ': ' + (job.title || msg.getSubject()) + ' | ผู้รับผิดชอบ: ' + (job.assignee || '-'));
      done.add(id);
    });
  });

  // เก็บรายการอีเมลที่ทำแล้วไว้ไม่ให้ลงซ้ำ (เก็บล่าสุด 1000 รายการ)
  props.setProperty('doneIds', JSON.stringify(Array.from(done).slice(-1000)));
  cleanupOldJobs_(props);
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
  const job = parseJobEmail(msg.getSubject(), msg.getPlainBody(), msg.getDate());
  Logger.log('ชื่อนัด: ' + job.title);
  Logger.log('วันที่: ' + (job.start || 'อ่านไม่ได้') + (job.allDay ? ' (ทั้งวัน)' : ''));
  Logger.log('ผู้รับผิดชอบ: ' + (job.assignee || 'ไม่พบในอีเมล') + ' → ' +
    (job.mine === true ? 'งานของเรา ✅' : job.mine === false ? 'งานคนอื่น ❌ ไม่ลงปฏิทิน' : 'ไม่รู้ว่าของใคร'));
  Logger.log('รายละเอียดในนัด:\n' + buildDescription_(job.fields, threads[0].getId()));
  // ข้อความในอีเมล (ส่งส่วนนี้ให้คนช่วยปรับสคริปต์ได้ ปิดชื่อ/เบอร์ลูกค้าก่อน)
  Logger.log('---- ข้อความในอีเมล (1500 ตัวอักษรแรก) ----\n' + msg.getPlainBody().slice(0, 1500));
}

/**
 * งานใหม่ของเรา → สร้างนัด / เลขที่งานเดิม → อัปเดตนัดเดิม (เช่น มีหมายเหตุหรือราคาเพิ่ม)
 * งานที่มอบหมายให้คนอื่น → ไม่ลง (ถ้าเคยลงไว้แล้วแต่ย้ายไปให้คนอื่น จะลบนัดออก)
 * คืนค่า 'saved' | 'notMine' | 'review'
 */
function saveJob_(calendar, props, job, threadId) {
  const key = job.fields.jobNo ? 'job_' + job.fields.jobNo : null;
  const saved = key ? JSON.parse(props.getProperty(key) || 'null') : null;
  let event = saved ? calendar.getEventById(saved.eventId) : null;

  if (job.mine === false) {
    if (event) event.deleteEvent();
    if (key) props.deleteProperty(key);
    return 'notMine';
  }
  // ไม่รู้ว่าของใคร: อัปเดตได้เฉพาะงานที่เคยลงไว้แล้ว (แปลว่าเคยยืนยันว่าเป็นของเรา)
  if (job.mine == null && !event && !CONFIG.includeIfNoAssignee) return 'review';

  // รวมข้อมูลเดิมกับข้อมูลใหม่ (ค่าที่ว่างในอีเมลใหม่จะใช้ค่าเดิม)
  const fields = Object.assign({}, saved ? saved.fields : {});
  Object.keys(job.fields).forEach(k => { if (job.fields[k]) fields[k] = job.fields[k]; });
  const title = buildTitle_(fields) || job.title;
  const description = buildDescription_(fields, threadId);

  if (event) {
    event.setTitle(title);
    event.setDescription(description);
    if (job.start) {
      if (job.allDay) event.setAllDayDate(job.start);
      else event.setTime(job.start, job.end);
    }
  } else if (job.start) {
    event = job.allDay
      ? calendar.createAllDayEvent(title, job.start, { description: description })
      : calendar.createEvent(title, job.start, job.end, { description: description });
    event.removeAllReminders();
    CONFIG.reminderMinutes.forEach(m => event.addPopupReminder(m));
  } else {
    return 'review';
  }

  if (key) props.setProperty(key, JSON.stringify({ eventId: event.getId(), fields: fields, updated: Date.now() }));
  return 'saved';
}

function buildTitle_(f) {
  const parts = [];
  if (f.jobNo) parts.push('#' + f.jobNo);
  if (f.customer) parts.push(f.customer);
  if (f.jobType) parts.push('· ' + f.jobType);
  return parts.length ? 'JoyFix ' + parts.join(' ') : '';
}

function buildDescription_(f, threadId) {
  const lines = [];
  SHOW_FIELDS.forEach(([k, label]) => { if (f[k]) lines.push(label + ': ' + f[k]); });
  if (f.workNote) lines.push('', 'หมายเหตุการทำงาน:', f.workNote);
  lines.push('', 'อีเมลต้นฉบับ: https://mail.google.com/mail/u/0/#all/' + threadId);
  return lines.join('\n');
}

/** ลบข้อมูลงานที่ไม่ได้อัปเดตเกิน 120 วัน (นัดในปฏิทินยังอยู่) */
function cleanupOldJobs_(props) {
  const cutoff = Date.now() - 120 * 86400000;
  const all = props.getProperties();
  Object.keys(all).forEach(k => {
    if (k.indexOf('job_') !== 0) return;
    try { if (JSON.parse(all[k]).updated < cutoff) props.deleteProperty(k); } catch (e) { props.deleteProperty(k); }
  });
}

function getOrCreateLabel_(name) {
  return GmailApp.getUserLabelByName(name) || GmailApp.createLabel(name);
}

// ---------------------------------------------------------------------------
// ส่วนอ่านข้อมูลจากอีเมล (แก้คำค้นตรงนี้ถ้าอีเมล JoyFix ใช้คำอื่น)
// ---------------------------------------------------------------------------

// ข้อมูลที่จะใส่ในนัด: [ชื่อในโค้ด, ชื่อที่แสดง] (หมายเหตุการทำงานแสดงแยกด้านล่าง)
const SHOW_FIELDS = [
  ['jobNo', 'เลขที่งาน'],
  ['customer', 'ชื่อลูกค้า'],
  ['jobType', 'ชนิดของงาน'],
  ['subTotal', 'รวมราคา'],
  ['vat', 'รวมภาษี'],
  ['total', 'ราคาสุทธิ'],
];

// คำนำหน้าที่ใช้หาแต่ละค่าในอีเมล เรียงจากที่ต้องการที่สุด
const FIELD_LABELS = {
  jobNo: ['เลขที่งาน', 'Job No'],
  customer: ['ชื่อลูกค้า', 'Customer'],
  jobType: ['ชนิดของงาน', 'ประเภทของงาน', 'ประเภทงาน'],
  subTotal: ['รวมราคา/Sub Total', 'Sub Total'],
  vat: ['รวมภาษี/Total VAT', 'Total VAT'],
  total: ['ราคาสุทธิ/Total', 'ราคาสุทธิ', 'Grand Total'],
  workNote: ['หมายเหตุการทำงาน'],
  date: ['วันที่นัดหมาย', 'วันนัดหมาย', 'วันที่นัด', 'วันนัด', 'Appointment'],
  time: ['เวลานัดหมาย', 'เวลานัด', 'เวลา'],
};

// ช่องที่บอกว่างานนี้เป็นของใคร (ถ้ามีชื่อเราในช่องใดช่องหนึ่ง = งานของเรา)
// หมายเหตุ: ไม่นับช่อง "ผู้รับ" (คนรับงานหน้าร้าน) ถ้าอยากนับด้วย ให้เพิ่ม 'ผู้รับ' ในรายการนี้
const ASSIGNEE_LABELS = ['ผู้ซ่อม', 'มอบหมายให้', 'มอบหมายงานให้', 'ผู้ได้รับมอบหมาย', 'ผู้รับผิดชอบ', 'ช่างผู้รับผิดชอบ', 'ช่าง', 'Assigned to', 'Technician'];

const TH_MONTHS = [
  ['มกราคม', 'ม.ค.'], ['กุมภาพันธ์', 'ก.พ.'], ['มีนาคม', 'มี.ค.'], ['เมษายน', 'เม.ย.'],
  ['พฤษภาคม', 'พ.ค.'], ['มิถุนายน', 'มิ.ย.'], ['กรกฎาคม', 'ก.ค.'], ['สิงหาคม', 'ส.ค.'],
  ['กันยายน', 'ก.ย.'], ['ตุลาคม', 'ต.ค.'], ['พฤศจิกายน', 'พ.ย.'], ['ธันวาคม', 'ธ.ค.'],
];
const EN_MONTHS = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];

/**
 * อ่านอีเมลหนึ่งฉบับ คืนค่า { title, start, end, allDay, fields: { jobNo, customer, jobType, subTotal, vat, total, workNote } }
 * start = null ถ้าหาวันที่นัดไม่เจอ
 */
function parseJobEmail(subject, body, receivedAt) {
  const text = String(body || '').replace(/\r/g, '').replace(/\u00a0/g, ' ');
  const fields = {};
  Object.keys(FIELD_LABELS).forEach(k => {
    if (k !== 'date' && k !== 'time') fields[k] = findField_(text, FIELD_LABELS[k]);
  });
  const job = { fields: fields, start: null, end: null, allDay: false };

  // งานนี้ของใคร: mine = true (ของเรา) / false (ของคนอื่น) / null (อีเมลไม่บอก)
  const assignees = ASSIGNEE_LABELS.map(l => findField_(text, [l])).filter(Boolean);
  job.assignee = assignees.join(', ');
  job.mine = assignees.length ? assignees.some(isMyName_) : null;

  // วันนัด: อ่านจากบรรทัด "วันนัดหมาย" เท่านั้น (ไม่เดาจากวันที่อื่นในอีเมล เช่น วันรับงาน)
  const dateLine = findField_(text, FIELD_LABELS.date);
  const date = findDate_(dateLine, receivedAt || new Date());
  const time = findTime_(findField_(text, FIELD_LABELS.time)) || findTime_(stripDates_(dateLine));

  if (date) {
    if (time) {
      job.start = new Date(date.y, date.m, date.d, time.h1, time.m1);
      job.end = time.h2 != null
        ? new Date(date.y, date.m, date.d, time.h2, time.m2)
        : new Date(job.start.getTime() + CONFIG.defaultDurationMinutes * 60000);
      if (job.end <= job.start) job.end = new Date(job.start.getTime() + CONFIG.defaultDurationMinutes * 60000);
    } else if (CONFIG.allDayIfNoTime) {
      job.start = new Date(date.y, date.m, date.d);
      job.allDay = true;
    }
  }

  job.title = buildTitle_(fields) || 'JoyFix: ' + String(subject || 'งานใหม่').trim();
  return job;
}

/** หาค่าหลังคำนำหน้า เช่น "ที่อยู่: 123 ถนน..." หรือ "ที่อยู่" แล้วค่าอยู่บรรทัดถัดไป */
function findField_(text, labels) {
  const lines = text.split(/[\n\t]/).map(s => s.trim()); // แยกทั้งบรรทัดและช่องตาราง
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

function isMyName_(value) {
  const v = String(value).replace(/\s+/g, '').toLowerCase();
  return CONFIG.myNames.some(n => n && v.indexOf(String(n).replace(/\s+/g, '').toLowerCase()) !== -1);
}

function escapeRe_(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}
