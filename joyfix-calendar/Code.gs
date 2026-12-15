/**
 * JoyFix → Google Calendar (ปุ่มกดส่งทีละงาน)
 *
 * เปิดหน้ารายละเอียดงานใน JoyFix แล้วกดบุ๊กมาร์ก "ส่งเข้าปฏิทิน"
 * บุ๊กมาร์กจะส่งข้อความบนหน้าจอมาที่สคริปต์นี้ สคริปต์อ่าน เลขที่งาน ลูกค้า ชนิดงาน วันนัดหมาย
 * ราคา และหมายเหตุการทำงาน แล้วลงนัดใน Google Calendar (กดซ้ำงานเดิม = อัปเดตนัดเดิม ไม่ซ้ำ)
 *
 * ติดตั้ง (ทำครั้งเดียว ดู README.md):
 *   1. วางโค้ดนี้ใน script.google.com แล้วบันทึก
 *   2. ทำให้ใช้งานได้ → การทำให้ใช้งานได้รายการใหม่ → เว็บแอป
 *      ดำเนินการในฐานะ: ฉัน / ผู้ที่มีสิทธิ์เข้าถึง: ทุกคน
 *   3. รันฟังก์ชัน makeBookmarklet → คัดลอกโค้ดบุ๊กมาร์กจาก log ไปสร้างบุ๊กมาร์กใน Chrome
 */

const CONFIG = {
  // ปฏิทินที่จะลงนัด: 'primary' = ปฏิทินหลักของบัญชีที่ติดตั้งสคริปต์
  calendarId: 'primary',

  // ชื่อเราใน JoyFix: ถ้าช่อง "ผู้ซ่อม" เป็นชื่อคนอื่น จะเตือนก่อนลงปฏิทิน
  myNames: ['ยศกร'],

  // วันเวลาของนัด: false = เวลาที่กดปุ่ม (บันทึกงานที่ทำ), true = วันนัดหมายใน JoyFix (ถ้ามี)
  useAppointmentDate: false,

  // ความยาวนัด (นาที) เมื่อใช้เวลาที่กดปุ่ม
  durationMinutes: 60,

  // ชื่อลูกค้าในชื่อนัด: true = ชื่อแรกอย่างเดียว (เช่น "กัณหา"), false = ชื่อเต็ม
  customerFirstNameOnly: true,

  // แจ้งเตือนก่อนนัด (นาที) [] = ไม่แจ้งเตือน
  reminderMinutes: [],
};

// ---------------------------------------------------------------------------
// ติดตั้ง
// ---------------------------------------------------------------------------

/** สร้างโค้ดบุ๊กมาร์ก (รันหลังจากทำให้ใช้งานได้เป็นเว็บแอปแล้ว) */
function makeBookmarklet() {
  const url = ScriptApp.getService().getUrl();
  if (!url) {
    Logger.log('ยังไม่ได้ทำให้ใช้งานได้เป็นเว็บแอป: กด "ทำให้ใช้งานได้" → "การทำให้ใช้งานได้รายการใหม่" → เว็บแอป ก่อน');
    return;
  }
  // บุ๊กมาร์กแค่โหลดตัวอ่านหน้าจอจากสคริปต์นี้ (แก้ตัวอ่านภายหลังได้โดยไม่ต้องสร้างบุ๊กมาร์กใหม่)
  const code = "javascript:(function(){var s=document.createElement('script');" +
    "s.src='" + url + "?js=1&k=" + getToken_() + "&_='+Date.now();" +
    "s.onerror=function(){alert('โหลดสคริปต์ส่งเข้าปฏิทินไม่ได้')};document.body.appendChild(s)})();";
  Logger.log('คัดลอกบรรทัดถัดไปทั้งบรรทัด ไปใส่ในช่อง URL ของบุ๊กมาร์ก:\n' + code);
}

/** เปลี่ยนรหัสลับ (ถ้าเผลอแชร์บุ๊กมาร์กให้คนอื่น) แล้วรัน makeBookmarklet ใหม่ */
function resetToken() {
  PropertiesService.getScriptProperties().deleteProperty('token');
  Logger.log('เปลี่ยนรหัสลับแล้ว รัน makeBookmarklet แล้วสร้างบุ๊กมาร์กใหม่');
}

/** หยุดตัวตั้งเวลาเก่า (ระบบอ่านอีเมลรุ่นก่อน) ถ้ายังมีอยู่ */
function stopAutomation() {
  ScriptApp.getProjectTriggers().forEach(t => ScriptApp.deleteTrigger(t));
  Logger.log('ลบตัวตั้งเวลาทั้งหมดแล้ว');
}

function getToken_() {
  const props = PropertiesService.getScriptProperties();
  let token = props.getProperty('token');
  if (!token) {
    token = Utilities.getUuid().replace(/-/g, '');
    props.setProperty('token', token);
  }
  return token;
}

// ---------------------------------------------------------------------------
// รับข้อมูลจากบุ๊กมาร์ก
// ---------------------------------------------------------------------------

function doGet(e) {
  const p = (e && e.parameter) || {};
  if (p.js === '1') {
    const js = p.k === getToken_() ? collectorJs_(ScriptApp.getService().getUrl(), p.k)
      : "alert('รหัสในบุ๊กมาร์กไม่ถูกต้อง รัน makeBookmarklet แล้วสร้างบุ๊กมาร์กใหม่')";
    return ContentService.createTextOutput(js).setMimeType(ContentService.MimeType.JAVASCRIPT);
  }
  return page_('JoyFix → ปฏิทิน', '<p>สคริปต์พร้อมใช้งาน เปิดหน้ารายละเอียดงานใน JoyFix แล้วกดบุ๊กมาร์กครับ</p>');
}

/**
 * โค้ดที่รันบนหน้า JoyFix: อ่านตารางทีละแถว/ทีละช่อง (รวมค่าในช่องกรอก/ตัวเลือก)
 * ต่อด้วยข้อความทั้งหน้า แล้วส่งมาที่ doPost ในแท็บใหม่
 */
function collectorJs_(url, token) {
  return '(' + function (U, K) {
    function cellText(c) {
      var f = c.querySelector('input:not([type=hidden]),select,textarea');
      if (f && !c.querySelector('table')) {
        if (f.tagName === 'SELECT') { var o = f.options[f.selectedIndex]; return o ? o.text : ''; }
        if (f.type === 'checkbox' || f.type === 'radio') return (c.innerText || '').trim();
        return f.value;
      }
      return (c.innerText || '').replace(/\s+/g, ' ').trim();
    }
    function rows(doc) {
      var out = [];
      [].forEach.call(doc.querySelectorAll('tr'), function (tr) {
        if (!tr.offsetParent && tr.getClientRects().length === 0) return; // แถวที่ซ่อนอยู่
        var cs = [].filter.call(tr.children, function (c) { return c.tagName === 'TD' || c.tagName === 'TH'; });
        if (cs.length) out.push(cs.map(cellText).join('\t'));
      });
      return out.join('\n');
    }
    var docs = [document];
    for (var i = 0; i < frames.length; i++) { try { docs.push(frames[i].document); } catch (e) {} }
    var t = docs.map(function (d) { return rows(d) + '\n=====\n' + d.body.innerText; }).join('\n=====\n');
    var f = document.createElement('form');
    f.method = 'POST'; f.action = U; f.target = '_blank'; f.style.display = 'none';
    [['token', K], ['text', t.slice(0, 300000)], ['page', location.href]].forEach(function (p) {
      var x = document.createElement('textarea'); x.name = p[0]; x.value = p[1]; f.appendChild(x);
    });
    document.body.appendChild(f); f.submit(); f.remove();
  }.toString() + ')(' + JSON.stringify(url) + ',' + JSON.stringify(token) + ');';
}

function doPost(e) {
  const p = (e && e.parameter) || {};
  if (p.token !== getToken_()) {
    return page_('❌ ไม่ได้รับอนุญาต', '<p>รหัสในบุ๊กมาร์กไม่ถูกต้อง รัน makeBookmarklet แล้วสร้างบุ๊กมาร์กใหม่</p>');
  }
  const job = parseJobText(p.text || '');

  if (!job.jobNo) {
    return page_('⚠️ ไม่พบเลขที่งาน', '<p>เปิดหน้า <b>รายละเอียดงาน</b> ที่มีเลขที่งานก่อน แล้วกดบุ๊กมาร์กอีกครั้ง</p>' +
      debug_(p.text, true));
  }
  if (job.technician && !isMyName_(job.technician) && p.force !== '1') {
    return page_('⚠️ งานนี้ผู้ซ่อมคือ ' + esc_(job.technician),
      '<p>ไม่ใช่ชื่อคุณ (' + esc_(CONFIG.myNames.join(', ')) + ') จึงยังไม่ลงปฏิทิน</p>' + preview_(job) +
      '<form method="post"><input type="hidden" name="token" value="' + esc_(p.token) + '">' +
      '<textarea name="text" style="display:none">' + esc_(p.text) + '</textarea>' +
      '<input type="hidden" name="force" value="1"><button>ลงปฏิทินอยู่ดี</button></form>');
  }

  const result = saveEvent_(job);
  return page_((result.updated ? '🔄 อัปเดตนัดแล้ว' : '✅ ลงปฏิทินแล้ว') + ': งาน #' + esc_(job.jobNo),
    preview_(job) + '<p><a href="' + result.link + '" target="_blank">เปิดใน Google Calendar</a></p>' +
    '<p style="color:#888">ปิดแท็บนี้ได้เลย</p>' + debug_(p.text, !job.customer));
}

function saveEvent_(job) {
  const props = PropertiesService.getScriptProperties();
  const calendar = CalendarApp.getCalendarById(CONFIG.calendarId) || CalendarApp.getDefaultCalendar();
  const key = 'job_' + job.jobNo;
  const title = buildTitle_(job);
  const description = buildDescription_(job);

  const oldId = props.getProperty(key);
  let event = oldId ? calendar.getEventById(oldId) : null;
  const updated = !!event;
  const useAppt = CONFIG.useAppointmentDate && job.date;
  if (event) {
    // กดซ้ำ: อัปเดตข้อความ (เวลาเดิมคงไว้ ยกเว้นตั้งให้ใช้วันนัดหมาย)
    event.setTitle(title);
    event.setDescription(description);
    if (useAppt) event.setAllDayDate(job.date);
  } else if (useAppt) {
    event = calendar.createAllDayEvent(title, job.date, { description: description });
  } else {
    const start = new Date();
    event = calendar.createEvent(title, start, new Date(start.getTime() + CONFIG.durationMinutes * 60000),
      { description: description });
  }
  if (!updated) {
    event.removeAllReminders();
    CONFIG.reminderMinutes.forEach(m => event.addPopupReminder(m));
    props.setProperty(key, event.getId());
  }
  const d = Utilities.formatDate(event.getStartTime(), Session.getScriptTimeZone(), 'yyyy/M/d');
  return { updated: updated, link: 'https://calendar.google.com/calendar/r/day/' + d };
}

// ---------------------------------------------------------------------------
// อ่านข้อความจากหน้ารายละเอียดงาน JoyFix
// ---------------------------------------------------------------------------

const FIELD_LABELS = {
  jobNo: ['เลขที่งาน'],
  customer: ['ชื่อลูกค้า', 'ชื่อ-นามสกุล', 'ชื่อ - นามสกุล', 'Customer Name'],
  jobType: ['ชนิดของงาน'],
  status: ['สถานะการทำงาน'],
  technician: ['ผู้ซ่อม'],
  date: ['วันนัดหมาย', 'วันที่นัดหมาย'],
  subTotal: ['รวมราคา/Sub Total', 'Sub Total'],
  vat: ['รวมภาษี/Total VAT', 'Total VAT'],
  total: ['ราคาสุทธิ/Total', 'ราคาสุทธิ'],
  workNote: ['หมายเหตุการทำงาน'],
};

// ป้ายของช่องอื่นบนหน้าเดียวกัน ใช้กันไม่ให้ช่องว่าง (เช่น ผู้ซ่อม ที่ยังไม่มีชื่อ) ไปหยิบป้ายถัดไปมาเป็นค่า
const KNOWN_LABELS = ['ผู้ส่งคืน', 'ส่งคืนเมื่อ', 'วันที่เริ่มงาน', 'ราคาประมาณ', 'รายละเอียดการรับงาน', 'สาขาที่รับงาน',
  'สถานะประกันการบริการ', 'งาน On-Site', 'ประเภทของงาน', 'รายละเอียดอื่นๆ', 'สิ่งที่นำมาด้วย', 'ความต้องการลูกค้า',
  'หมายเลขงาน', 'ซ่อมครั้งที่', 'เปิดงานรวม', 'ผู้รับ', 'รับงานเมื่อ', 'หมายเหตุการออกบิล', 'รหัส', 'ที่อยู่', 'โทรศัพท์', 'มือถือ',
  'ยี่ห้อ/ลักษณะ', 'รุ่นเฉพาะ', 'สี', 'SN', 'รหัสอื่นๆ', 'วันที่เริ่มต้นประกัน', 'วันที่หมดประกัน', 'สาขาที่เพิ่ม', 'หมายเหตุ',
  'ข้อมูลลูกค้า', 'สินค้า', 'การบริการ', 'ผู้รับงาน', 'ผู้เริ่มต้นงาน', 'ผู้ดำเนินการเสร็จ', 'ผู้ปิดงาน', 'รายการ', 'ประเภท']
  .concat([].concat.apply([], Object.keys(FIELD_LABELS).map(k => FIELD_LABELS[k])));

function parseJobText(text) {
  text = String(text).replace(/\r/g, '').replace(/\u00a0/g, ' ');
  const job = {};
  Object.keys(FIELD_LABELS).forEach(k => { job[k] = findField_(text, FIELD_LABELS[k]); });
  job.date = parseDate_(job.date);
  const fee = parseFee_(text);
  job.fee = fee.fee;
  job.paid = fee.paid;
  return job;
}

/**
 * อ่านตาราง "รายงานผลการบริการ": รวมรายการที่เป็นบวก = ค่าบริการ
 * มีรายการติดลบ (เช่น ลูกค้าจ่ายค่าบริการล่วงหน้า) = ชำระเงินแล้ว
 */
function parseFee_(text) {
  let fee = 0, negative = false;
  // ใช้เฉพาะส่วนตาราง (ก่อนเส้น =====) ไม่ให้นับรายการซ้ำกับข้อความทั้งหน้า
  text.split('\n=====\n')[0].split('\n').forEach(line => {
    const cells = line.split('\t').map(c => c.trim()).filter(c => c !== '');
    if (cells.length < 4 || !/^\d+\.$/.test(cells[0])) return;
    const nums = cells.filter(c => /^-?[\d,]+\.\d{2}$/.test(c));
    if (!nums.length) return;
    const amount = parseFloat(nums[nums.length - 1].replace(/,/g, ''));
    if (amount > 0) fee += amount;
    if (amount < 0) negative = true;
  });
  return { fee: fee, paid: fee > 0 && negative };
}

/**
 * หาค่าของช่อง รองรับ 3 แบบ:
 *   ป้าย<TAB>ค่า (แถวเดียวกัน) / ป้าย: ค่า (ช่องเดียวกัน) / ป้ายเป็นหัวคอลัมน์ ค่าอยู่แถวถัดไปตำแหน่งเดียวกัน
 */
function findField_(text, labels) {
  const rows = text.split('\n').map(r => r.split('\t').map(c => c.trim()));
  for (const label of labels) {
    const re = new RegExp('^' + escapeRe_(label) + '\\s*[:：]?\\s*(.*)$');
    for (let r = 0; r < rows.length; r++) {
      for (let j = 0; j < rows[r].length; j++) {
        const m = rows[r][j].match(re);
        if (!m) continue;
        let v = m[1].trim();
        if (!v && j + 1 < rows[r].length) {
          const next = rows[r][j + 1];
          if (!isLabel_(next)) v = next; // ค่าอยู่ช่องถัดไป (ว่างได้ เช่น ผู้ซ่อมที่ยังไม่มีชื่อ)
          else if (rows[r + 1] && rows[r + 1].length === rows[r].length && !isLabel_(rows[r + 1][j])) v = rows[r + 1][j];
        } else if (!v && j === rows[r].length - 1) {
          // ป้ายอยู่ช่องสุดท้ายของแถว: ค่าอยู่บรรทัดถัดไป
          const nextRow = (rows.slice(r + 1).find(x => x.join('') !== '') || []);
          if (nextRow.length === 1 && !isLabel_(nextRow[0])) v = nextRow[0];
        }
        if (v) return v.replace(/\s+/g, ' ');
      }
    }
  }
  return '';
}

function isLabel_(s) {
  const t = s.replace(/\s*[:：]\s*$/, '');
  return KNOWN_LABELS.indexOf(t) !== -1;
}

const EN_MONTHS = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];
const TH_MONTHS = ['ม.ค.', 'ก.พ.', 'มี.ค.', 'เม.ย.', 'พ.ค.', 'มิ.ย.', 'ก.ค.', 'ส.ค.', 'ก.ย.', 'ต.ค.', 'พ.ย.', 'ธ.ค.'];
const TH_MONTHS_FULL = ['มกราคม', 'กุมภาพันธ์', 'มีนาคม', 'เมษายน', 'พฤษภาคม', 'มิถุนายน', 'กรกฎาคม', 'สิงหาคม', 'กันยายน', 'ตุลาคม', 'พฤศจิกายน', 'ธันวาคม'];

/** "16 DECEMBER 2569", "16 ธันวาคม 2569", "16 ธ.ค. 2569", "16/12/2569" → Date */
function parseDate_(s) {
  if (!s) return null;
  let d, mo, y, m;
  if ((m = s.match(/(\d{1,2})\s+([A-Za-z]{3})[A-Za-z]*\.?,?\s+(\d{4})/))) {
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
  if (mo == null || mo < 0 || !d) return null;
  if (y > 2400) y -= 543; // พ.ศ. → ค.ศ.
  return new Date(y, mo, d);
}

// ---------------------------------------------------------------------------
// สร้างข้อความในนัด
// ---------------------------------------------------------------------------

/** "#13458 กัณหา Printer 1.ลูกค้าแจ้งว่า ... ค่าบริการ 299 บาท ชำระเงินแล้ว" */
function buildTitle_(job) {
  let customer = String(job.customer || '').replace(/^(คุณ|นาย|นางสาว|นาง|น\.ส\.)\s*/, '');
  if (CONFIG.customerFirstNameOnly) customer = customer.split(/\s+/)[0];
  const type = String(job.jobType || '').replace(/\s*\(.*$/, ''); // "Printer(เครื่องพิมพ์)" → "Printer"
  const parts = ['#' + job.jobNo, customer, type, job.workNote];
  if (job.fee && !/ค่าบริการ/.test(job.workNote || '')) {
    parts.push('ค่าบริการ ' + fmtMoney_(job.fee) + ' บาท' + (job.paid ? ' ชำระเงินแล้ว' : ''));
  }
  return parts.filter(Boolean).join(' ');
}

function buildDescription_(job) {
  const lines = [buildTitle_(job), ''];
  if (job.status) lines.push('สถานะ: ' + job.status);
  if (job.technician) lines.push('ผู้ซ่อม: ' + job.technician);
  lines.push('อัปเดตล่าสุด: ' + Utilities.formatDate(new Date(), Session.getScriptTimeZone(), 'd/M/yyyy HH:mm'));
  return lines.join('\n');
}

function fmtMoney_(n) {
  return n % 1 === 0 ? String(n) : n.toFixed(2);
}

/** แสดงข้อความที่บุ๊กมาร์กส่งมา (ใช้หาสาเหตุเวลาอ่านบางช่องไม่ได้) */
function debug_(text, open) {
  const cells = String(text || '').split(/[\n\t]/).map(s => s.trim()).filter(Boolean).slice(0, 150);
  return '<details' + (open ? ' open' : '') + ' style="margin-top:24px;color:#555"><summary>ข้อความที่อ่านได้จากหน้า JoyFix (' +
    cells.length + ' ช่องแรก) — ถ้าข้อมูลไม่ครบ แคปส่วนนี้ส่งให้คนช่วยปรับ</summary><ol style="font-size:13px">' +
    cells.map(c => '<li>' + esc_(c.slice(0, 200)) + '</li>').join('') + '</ol></details>';
}

function preview_(job) {
  const row = (k, v) => v ? '<tr><th>' + k + '</th><td>' + esc_(v) + '</td></tr>' : '';
  return '<table>' +
    row('เลขที่งาน', job.jobNo) + row('ชื่อลูกค้า', job.customer) + row('ชนิดของงาน', job.jobType) +
    row('วันนัดหมาย', job.date ? Utilities.formatDate(job.date, Session.getScriptTimeZone(), 'd/M/yyyy') : '') +
    row('ผู้ซ่อม', job.technician) + row('สถานะ', job.status) + row('หมายเหตุการทำงาน', job.workNote) +
    row('ค่าบริการ', job.fee ? fmtMoney_(job.fee) + ' บาท' + (job.paid ? ' (ชำระแล้ว)' : '') : '') +
    '</table><p><b>ชื่อนัดในปฏิทิน:</b><br>' + esc_(buildTitle_(job)) + '</p>';
}

function page_(title, body) {
  return HtmlService.createHtmlOutput(
    '<meta name="viewport" content="width=device-width,initial-scale=1">' +
    '<style>body{font-family:sans-serif;padding:16px;max-width:720px;margin:auto}' +
    'th{text-align:left;vertical-align:top;padding:4px 12px 4px 0;white-space:nowrap}td{padding:4px 0}' +
    'button{font-size:16px;padding:8px 16px}</style>' +
    '<h2>' + title + '</h2>' + body).setTitle('JoyFix → ปฏิทิน');
}

// ---------------------------------------------------------------------------
// ตัวช่วย
// ---------------------------------------------------------------------------

function isMyName_(value) {
  const v = String(value).replace(/\s+/g, '').toLowerCase();
  return CONFIG.myNames.some(n => n && v.indexOf(String(n).replace(/\s+/g, '').toLowerCase()) !== -1);
}

function esc_(s) {
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function escapeRe_(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}
