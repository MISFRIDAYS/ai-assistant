/**
 * JoyFix → Google Calendar (ระบบกลางของร้าน: ปุ่มกดส่งทีละงาน)
 *
 * พนักงานแต่ละคนมีบุ๊กมาร์ก "ส่งเข้าปฏิทิน" ของตัวเอง
 * เปิดหน้ารายละเอียดงานใน JoyFix → กดบุ๊กมาร์ก → งานลงปฏิทินของคนที่กด
 *
 * สคริปต์ติดตั้งครั้งเดียวที่บัญชีกลาง (ผู้ดูแล) พนักงานแชร์ปฏิทินของตัวเองให้บัญชีกลาง
 * แบบ "ทำการเปลี่ยนแปลงกิจกรรม" แล้วผู้ดูแลเพิ่มชื่อในหน้า "จัดการพนักงาน"
 *
 * ติดตั้ง (ผู้ดูแล ทำครั้งเดียว ดู README.md):
 *   1. วางโค้ดนี้ใน script.google.com แล้วบันทึก
 *   2. ทำให้ใช้งานได้ → เว็บแอป (ดำเนินการในฐานะ: ฉัน / ผู้ที่มีสิทธิ์เข้าถึง: ทุกคน)
 *   3. รัน adminLink → เปิดลิงก์ใน log = หน้าจัดการพนักงาน
 */

function appUrl_() {
  const u = String(CONFIG.webAppUrl || '').trim().replace(/\/u\/\d+\//, '/');
  return u || ScriptApp.getService().getUrl();
}

const CONFIG = {
  // ลิงก์เว็บแอป (ลงท้าย /exec) จาก "ทำให้ใช้งานได้ → จัดการการทำให้ใช้งานได้"
  // ต้องใส่ ไม่งั้นเครื่องอื่นจะเปิดแล้วเจอหน้า Google ไดรฟ์
  webAppUrl: '',

  // วันเวลาของนัด: false = เวลาที่กดปุ่ม, true = วันนัดหมายใน JoyFix (ถ้ามี)
  useAppointmentDate: false,

  // ความยาวนัด (นาที) เมื่อใช้เวลาที่กดปุ่ม
  durationMinutes: 60,

  // ชื่อลูกค้าในชื่อนัด: true = ชื่อแรกอย่างเดียว, false = ชื่อเต็ม
  customerFirstNameOnly: false,

  // แจ้งเตือนก่อนนัด (นาที) [] = ไม่แจ้งเตือน
  reminderMinutes: [],
};

// ---------------------------------------------------------------------------
// ผู้ดูแล: รันใน script.google.com
// ---------------------------------------------------------------------------

/** แสดงลิงก์หน้า "จัดการพนักงาน" (ลิงก์นี้เป็นของผู้ดูแลเท่านั้น อย่าแชร์) */
function adminLink() {
  const url = appUrl_();
  if (!url) {
    Logger.log('ยังไม่ได้ทำให้ใช้งานได้เป็นเว็บแอป: กด "ทำให้ใช้งานได้" → "การทำให้ใช้งานได้รายการใหม่" → เว็บแอป ก่อน');
    return;
  }
  if (!/\/exec$/.test(url)) {
    Logger.log('⚠️ ยังไม่ได้ใส่ webAppUrl ใน CONFIG: คัดลอก URL ที่ลงท้าย /exec จาก "จัดการการทำให้ใช้งานได้" มาใส่ก่อน ไม่งั้นเครื่องอื่นจะเจอหน้า Google ไดรฟ์\n(ตอนนี้ได้: ' + url + ')');
    return;
  }
  getUsers_(); // ย้ายข้อมูลจากรุ่นก่อน (ถ้ามี)
  Logger.log('เปิดลิงก์นี้เพื่อจัดการพนักงาน (อย่าแชร์ลิงก์นี้):\n' + url + '?admin=' + adminKey_());
}

/** ชื่อเดิมจากรุ่นก่อน: แสดงลิงก์ผู้ดูแลเหมือน adminLink */
function makeBookmarklet() { adminLink(); }

/** เปลี่ยนรหัสผู้ดูแล (ถ้าลิงก์ผู้ดูแลหลุด) */
function resetAdminKey() {
  PropertiesService.getScriptProperties().deleteProperty('adminKey');
  adminLink();
}

/** หยุดตัวตั้งเวลาเก่า (ระบบอ่านอีเมลรุ่นก่อน) ถ้ายังมีอยู่ */
function stopAutomation() {
  ScriptApp.getProjectTriggers().forEach(t => ScriptApp.deleteTrigger(t));
  Logger.log('ลบตัวตั้งเวลาทั้งหมดแล้ว');
}

// ---------------------------------------------------------------------------
// ข้อมูลพนักงาน: { token: { name: 'ยศกร', calendarId: 'xxx@gmail.com' | 'primary', legacy?: true } }
// ---------------------------------------------------------------------------

function getUsers_() {
  const props = PropertiesService.getScriptProperties();
  let users = JSON.parse(props.getProperty('users') || 'null');
  if (!users) {
    users = {};
    // รุ่นก่อนมีบุ๊กมาร์กเดียวของเจ้าของสคริปต์: ย้ายมาเป็นพนักงานคนแรก บุ๊กมาร์กเดิมใช้ต่อได้
    const old = props.getProperty('token');
    if (old) users[old] = { name: 'ยศกร', calendarId: 'primary', legacy: true };
    props.setProperty('users', JSON.stringify(users));
  }
  return users;
}

function saveUsers_(users) {
  PropertiesService.getScriptProperties().setProperty('users', JSON.stringify(users));
}

function adminKey_() {
  const props = PropertiesService.getScriptProperties();
  let key = props.getProperty('adminKey');
  if (!key) {
    key = Utilities.getUuid().replace(/-/g, '');
    props.setProperty('adminKey', key);
  }
  return key;
}

function calendarOf_(user) {
  if (user.calendarId === 'primary') return CalendarApp.getDefaultCalendar();
  let cal = CalendarApp.getCalendarById(user.calendarId);
  if (!cal) {
    try { cal = CalendarApp.subscribeToCalendar(user.calendarId); } catch (e) { cal = null; }
  }
  return cal;
}

/**
 * โค้ดบุ๊กมาร์ก: มีตัวอ่านหน้าจออยู่ในตัว (ไม่ต้องโหลดสคริปต์จาก Google)
 * ใช้ได้ทุกเครื่อง ไม่ว่า Chrome จะ login บัญชีไหน
 */
function bookmarkletFor_(token, mode) {
  const js = collectorJs_(appUrl_(), token, mode)
    .replace(/[ \t]\/\/ [^\n]*/g, '')   // ลบคอมเมนต์ท้ายบรรทัด (ไม่งั้นพอรวมเป็นบรรทัดเดียวโค้ดจะพัง)
    .replace(/\s*\n\s*/g, ' ');
  return 'javascript:' + js + 'void 0;';
}

// ---------------------------------------------------------------------------
// หน้าเว็บ
// ---------------------------------------------------------------------------

function doGet(e) {
  const p = (e && e.parameter) || {};
  const users = getUsers_();
  if (p.js === '1') {
    const js = users[p.k] ? collectorJs_(appUrl_(), p.k)
      : "alert('บุ๊กมาร์กนี้ใช้ไม่ได้แล้ว ขอลิงก์ตั้งค่าใหม่จากผู้ดูแล')";
    return ContentService.createTextOutput(js).setMimeType(ContentService.MimeType.JAVASCRIPT);
  }
  if (p.setup && users[p.setup]) return setupPage_(p.setup, users[p.setup]);
  if (p.admin && p.admin === adminKey_()) return adminPage_('');
  return page_('JoyFix → ปฏิทิน', '<p>ระบบพร้อมใช้งาน ขอลิงก์ตั้งค่าของคุณจากผู้ดูแลร้าน</p>');
}

function doPost(e) {
  const p = (e && e.parameter) || {};
  if (p.line) return p.line === lineKey_() ? lineWebhook_(e) : ContentService.createTextOutput('OK');
  if (p.action === 'line_done' || p.action === 'line_page') return lineStaffAction_(p);
  if (p.action) return adminAction_(p);

  const users = getUsers_();
  const user = users[p.token];
  if (!user) {
    return page_('❌ บุ๊กมาร์กนี้ใช้ไม่ได้แล้ว', '<p>ขอลิงก์ตั้งค่าใหม่จากผู้ดูแลร้าน</p>');
  }
  const job = parseJobText(p.text || '');
  if (p.mode === 'line') return lineStaffPage_(p.token, job, '');

  if (!job.jobNo) {
    return page_('⚠️ ไม่พบเลขที่งาน', '<p>เปิดหน้า <b>รายละเอียดงาน</b> ที่มีเลขที่งานก่อน แล้วกดบุ๊กมาร์กอีกครั้ง</p>' +
      debug_(p.text, true));
  }
  if (job.technician && !isMyName_(job.technician, user.name) && p.force !== '1') {
    return page_('⚠️ งานนี้ผู้ซ่อมคือ ' + esc_(job.technician),
      '<p>ไม่ใช่ชื่อคุณ (' + esc_(user.name) + ') จึงยังไม่ลงปฏิทิน</p>' + preview_(job) +
      '<form method="post" action="' + appUrl_() + '" target="_top">' +
      '<input type="hidden" name="token" value="' + esc_(p.token) + '">' +
      '<textarea name="text" style="display:none">' + esc_(p.text) + '</textarea>' +
      '<input type="hidden" name="force" value="1"><button>ลงปฏิทินอยู่ดี</button></form>');
  }

  const calendar = calendarOf_(user);
  if (!calendar) {
    return page_('❌ ยังเข้าปฏิทินของ ' + esc_(user.name) + ' ไม่ได้',
      '<p>แชร์ปฏิทินให้ <b>' + esc_(Session.getEffectiveUser().getEmail()) + '</b> แบบ "ทำการเปลี่ยนแปลงกิจกรรม" ก่อน ' +
      '(ดูวิธีในลิงก์ตั้งค่าที่ได้รับจากผู้ดูแล)</p>');
  }
  const result = saveEvent_(calendar, job, user.legacy ? 'job_' + job.jobNo : 'job_' + p.token.slice(0, 8) + '_' + job.jobNo);
  return page_((result.updated ? '🔄 อัปเดตนัดแล้ว' : '✅ ลงปฏิทินแล้ว') + ': งาน #' + esc_(job.jobNo),
    '<p>ปฏิทินของ <b>' + esc_(user.name) + '</b></p>' + preview_(job) +
    '<p><a href="' + result.link + '" target="_blank" style="display:inline-block;background:#1a73e8;color:#fff;' +
      'font-size:20px;padding:14px 22px;border-radius:8px;text-decoration:none">📅 เปิด Google Calendar (โหลดใหม่ล่าสุด)</a></p>' +
    '<p style="color:#888">นัดถูกบันทึกในปฏิทินแล้วตอนนี้ แอปปฏิทินในมือถือจะอัปเดตเองภายในไม่กี่วินาที ' +
      '(ถ้ายังไม่ขึ้น: แอป Google Calendar → ☰ → รีเฟรช) ปิดแท็บนี้ได้เลย</p>' + debug_(p.text, !job.customer));
}

function saveEvent_(calendar, job, key) {
  const props = PropertiesService.getScriptProperties();
  const title = buildTitle_(job);
  const description = buildDescription_(job);

  const oldId = props.getProperty(key);
  let event = null;
  try { event = oldId ? calendar.getEventById(oldId) : null; } catch (e) { event = null; }
  // นัดที่ถูกลบในปฏิทินไปแล้ว getEventById ยังคืนค่ามาได้ → เช็กว่ายังอยู่จริง ถ้าไม่อยู่ สร้างใหม่
  if (event) {
    try {
      const st = event.getStartTime(), en = event.getEndTime();
      const alive = calendar.getEvents(new Date(st.getTime() - 60000), new Date(en.getTime() + 60000))
        .some(x => x.getId() === event.getId());
      if (!alive) event = null;
    } catch (e) { event = null; }
  }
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
// หน้าจัดการพนักงาน (ผู้ดูแล)
// ---------------------------------------------------------------------------

function adminAction_(p) {
  if (p.admin !== adminKey_()) return page_('❌ ไม่ได้รับอนุญาต', '');
  const users = getUsers_();
  let msg = '';
  if (p.action === 'add') {
    const name = String(p.name || '').trim();
    let cal = String(p.calendar || '').trim().toLowerCase();
    if (!name || !cal) return adminPage_('⚠️ ใส่ทั้งชื่อใน JoyFix และอีเมล Google');
    if (cal === Session.getEffectiveUser().getEmail().toLowerCase()) cal = 'primary';
    const token = Utilities.getUuid().replace(/-/g, '');
    users[token] = { name: name, calendarId: cal };
    msg = '✅ เพิ่ม ' + name + ' แล้ว ส่ง "ลิงก์ตั้งค่า" ให้เขาทาง LINE ส่วนตัว';
  } else if (p.action === 'remove' && users[p.token]) {
    msg = '🗑️ ลบ ' + users[p.token].name + ' แล้ว (บุ๊กมาร์กของเขาใช้ไม่ได้ทันที)';
    delete users[p.token];
  } else if (p.action === 'line_token') {
    const t = String(p.lineToken || '').trim();
    PropertiesService.getScriptProperties().setProperty('lineToken', t);
    msg = t && lineInfo_(true) ? '✅ เชื่อม LINE OA แล้ว' : '❌ token ใช้ไม่ได้ คัดลอก Channel access token (long-lived) มาใหม่';
  } else if (p.action === 'rename' && users[p.token]) {
    users[p.token].name = String(p.name || '').trim() || users[p.token].name;
    msg = '✏️ แก้ชื่อแล้ว';
  }
  saveUsers_(users);
  return adminPage_(msg);
}

function adminPage_(msg) {
  const url = appUrl_();
  const key = adminKey_();
  const me = Session.getEffectiveUser().getEmail();
  const users = getUsers_();
  const form = (action, fields, button, extra) =>
    '<form method="post" action="' + url + '" target="_top" style="display:inline" ' + (extra || '') + '>' +
    '<input type="hidden" name="admin" value="' + key + '"><input type="hidden" name="action" value="' + action + '">' +
    fields + '<button>' + button + '</button></form>';

  const rows = Object.keys(users).map(t => {
    const u = users[t];
    const ok = !!calendarOf_(u);
    const setup = url + '?setup=' + t;
    return '<tr><td>' + form('rename', '<input type="hidden" name="token" value="' + t + '">' +
        '<input name="name" value="' + esc_(u.name) + '" size="10">', '💾') + '</td>' +
      '<td>' + esc_(u.calendarId === 'primary' ? me : u.calendarId) + '<br>' +
        (ok ? '✅ เข้าปฏิทินได้' : '❌ ยังไม่ได้แชร์ปฏิทินให้ ' + esc_(me)) + '</td>' +
      '<td><input value="' + esc_(setup) + '" readonly onclick="this.select()" size="22"> ' +
        '<button onclick="copy(this.previousElementSibling)">คัดลอก</button></td>' +
      '<td>' + form('remove', '<input type="hidden" name="token" value="' + t + '">', 'ลบ',
        'onsubmit="return confirm(\'ลบ ' + esc_(u.name) + '?\')"') + '</td></tr>';
  }).join('');

  return page_('👥 จัดการพนักงาน (JoyFix → ปฏิทิน)',
    (msg ? '<p style="background:#eef;padding:8px">' + esc_(msg) + '</p>' : '') +
    '<table border="1" cellpadding="6" style="border-collapse:collapse;width:100%">' +
    '<tr><th>ชื่อใน JoyFix</th><th>ปฏิทิน</th><th>ลิงก์ตั้งค่า (ส่งให้พนักงาน)</th><th></th></tr>' +
    (rows || '<tr><td colspan="4">ยังไม่มีพนักงาน</td></tr>') + '</table>' +
    '<h3>➕ เพิ่มพนักงาน</h3>' +
    form('add', '<p>ชื่อใน JoyFix (ชื่อจริง ตามช่อง "ผู้ซ่อม") <input name="name" placeholder="เช่น วิเชษฐา"></p>' +
      '<p>อีเมล Google ของเขา (ปฏิทินที่จะลง) <input name="calendar" type="email" placeholder="name@gmail.com" size="28"></p>', 'เพิ่ม') +
    '<h3>ขั้นตอนต่อพนักงาน 1 คน</h3><ol>' +
    '<li>เพิ่มชื่อและอีเมลด้านบน</li>' +
    '<li>กด "คัดลอก" ลิงก์ตั้งค่าของเขา แล้วส่งให้ทาง LINE <b>ส่วนตัว</b></li>' +
    '<li>เขาเปิดลิงก์ แล้วทำตาม (แชร์ปฏิทินให้ ' + esc_(me) + ' + สร้างบุ๊กมาร์ก)</li>' +
    '<li>กลับมาหน้านี้ (รีเฟรช) ช่องปฏิทินต้องเป็น ✅</li></ol>' +
    lineAdminSection_(form) +
    '<p style="color:#a00">ลิงก์หน้านี้เป็นของผู้ดูแลเท่านั้น อย่าแชร์</p>' + copyScript_());
}

function lineAdminSection_(form) {
  const info = lineReady_() ? lineInfo_() : null;
  const quota = info ? lineQuota_() : null;
  const hook = lineWebhookUrl_();
  return '<h3>💬 LINE OA (ส่งใบงาน / แจ้งงานเสร็จ / ติดตามงาน)</h3>' +
    '<p>สถานะ: ' + (info ? '✅ เชื่อมแล้ว: <b>' + esc_(info.displayName) + '</b> (' + esc_(info.basicId) + ')' : '❌ ยังไม่ได้เชื่อม') + '</p>' +
    (quota ? '<p>ข้อความแจ้งงานเสร็จเดือนนี้: ใช้ไป ' + quota.used + ' / ' + quota.limit + ' (เกินนี้ระบบไม่ส่ง = ไม่เสียเงิน)</p>' : '') +
    form('line_token', '<p>Channel access token (long-lived) <input name="lineToken" type="password" size="28"></p>', 'บันทึก token') +
    '<p>Webhook URL (วางใน LINE Developers → Messaging API → Webhook URL):</p>' +
    '<input value="' + esc_(hook) + '" readonly onclick="this.select()" size="40"> ' +
    '<button onclick="copy(this.previousElementSibling)">คัดลอก</button>' +
    (info ? '<p><a href="' + lineDb_().getUrl() + '" target="_blank">📊 เปิด Google Sheet ข้อมูลงานและลูกค้า LINE</a></p>' : '') +
    '<p style="color:#666">หลังเชื่อมแล้ว ส่ง "ลิงก์ตั้งค่า" ให้พนักงานอีกครั้ง จะมีบุ๊กมาร์ก LINE ลูกค้า เพิ่มมา</p>';
}

function setupPage_(token, user) {
  const me = Session.getEffectiveUser().getEmail();
  const bm = bookmarkletFor_(token);
  const shareStep = user.calendarId === 'primary' ? '' :
    '<li><b>แชร์ปฏิทินให้ระบบ (ครั้งเดียว)</b> — ต้องทำในเบราว์เซอร์ (มือถือ/แท็บเล็ตให้เปิด calendar.google.com แบบ "เว็บไซต์เดสก์ท็อป")<ol>' +
      '<li>เปิด <a href="https://calendar.google.com/calendar/r/settings" target="_blank">ตั้งค่า Google Calendar</a> ด้วยบัญชี <b>' + esc_(user.calendarId) + '</b></li>' +
      '<li>ทางซ้าย "การตั้งค่าสำหรับปฏิทินของฉัน" → เลือกปฏิทินชื่อของคุณ</li>' +
      '<li>"แชร์กับบุคคลหรือกลุ่มที่เจาะจง" → เพิ่มบุคคล → ใส่ <b>' + esc_(me) + '</b></li>' +
      '<li>สิทธิ์: <b>ทำการเปลี่ยนแปลงกิจกรรม</b> → ส่ง</li></ol></li>';
  return page_('📅 ตั้งค่าปุ่ม "ส่งเข้าปฏิทิน" ของ ' + esc_(user.name),
    '<ol>' + shareStep +
    '<li><b>สร้างบุ๊กมาร์กใน Chrome</b><ol>' +
      '<li>กด "คัดลอกโค้ดบุ๊กมาร์ก" ด้านล่าง</li>' +
      '<li>กด ⭐ บุ๊กมาร์กหน้านี้ → แก้ไข → ชื่อ <b>ส่งเข้าปฏิทิน</b> → ลบ URL เดิม แล้ววางโค้ดที่คัดลอก → บันทึก</li></ol>' +
      '<textarea readonly rows="4" style="width:100%" onclick="this.select()">' + esc_(bm) + '</textarea>' +
      '<button style="font-size:18px" onclick="copy(this.previousElementSibling)">📋 คัดลอกโค้ดบุ๊กมาร์ก</button></li>' +
    '<li><b>ใช้งาน</b>: ใน JoyFix แตะเลือกแถวงานในรายการ (หรือเปิดหน้ารายละเอียดงาน) →<ul>' +
      '<li>คอมพิวเตอร์: กดบุ๊กมาร์ก "ส่งเข้าปฏิทิน"</li>' +
      '<li>มือถือ/แท็บเล็ต: แตะช่องที่อยู่ → พิมพ์ <b>ส่งเข้าปฏิทิน</b> → แตะรายการที่มี ⭐</li></ul></li>' +
    (lineReady_() ? '<li><b>บุ๊กมาร์ก LINE ลูกค้า</b> (ส่งใบงาน + แจ้งงานเสร็จทาง LINE OA) สร้างแบบเดียวกัน ชื่อ <b>LINE ลูกค้า</b>' +
      '<textarea readonly rows="4" style="width:100%" onclick="this.select()">' + esc_(bookmarkletFor_(token, 'line')) + '</textarea>' +
      '<button style="font-size:18px" onclick="copy(this.previousElementSibling)">📋 คัดลอกโค้ดบุ๊กมาร์ก LINE</button>' +
      '<br>ใช้งาน: เลือกงานใน JoyFix แล้วกด "LINE ลูกค้า" → ให้ลูกค้าสแกน QR / งานเสร็จกด "แจ้งลูกค้าว่างานเสร็จ"</li>' : '') +
    '</ol>' +
    '<p style="color:#a00">ลิงก์และบุ๊กมาร์กนี้เป็นของคุณคนเดียว อย่าส่งต่อ</p>' + copyScript_());
}

function copyScript_() {
  return '<script>function copy(el){el.select();el.setSelectionRange(0,99999);' +
    'var ok=false;try{ok=document.execCommand("copy")}catch(e){}' +
    'if(navigator.clipboard){navigator.clipboard.writeText(el.value).then(function(){alert("คัดลอกแล้ว")},function(){if(!ok)alert("กดค้างที่ช่องแล้วเลือก คัดลอก")});}' +
    'else alert(ok?"คัดลอกแล้ว":"กดค้างที่ช่องแล้วเลือก คัดลอก")}</script>';
}

/**
 * โค้ดที่รันบนหน้า JoyFix แล้วส่งข้อมูลมาที่ doPost ในแท็บใหม่
 *   - อยู่หน้ารายการงานและเลือกแถวไว้: กด "ดูข้อมูล" ให้เอง รอหน้ารายละเอียดโหลด แล้วอ่านเฉพาะหน้าต่างนั้น
 *   - อยู่หน้ารายละเอียดงาน (ไม่มีแถวที่เลือก): อ่านทั้งหน้าเหมือนเดิม
 * อ่านตารางทีละแถว/ทีละช่อง (รวมค่าในช่องกรอก/ตัวเลือก) ต่อด้วยข้อความทั้งส่วน
 */
function collectorJs_(url, token, mode) {
  return '(' + function (U, K, M) {
    var B = document.body;
    function vis(e) { return !!(e.offsetParent || e.getClientRects().length); }
    function cellText(c) {
      var f = c.querySelector('input:not([type=hidden]),select,textarea');
      if (f && !c.querySelector('table')) {
        if (f.tagName === 'SELECT') { var o = f.options[f.selectedIndex]; return o ? o.text : ''; }
        if (f.type === 'checkbox' || f.type === 'radio') return (c.innerText || '').trim();
        return f.value;
      }
      return (c.innerText || '').replace(/\s+/g, ' ').trim();
    }
    function rows(root) {
      var out = [];
      [].forEach.call(root.querySelectorAll('tr'), function (tr) {
        if (!vis(tr)) return;
        var cs = [].filter.call(tr.children, function (c) { return c.tagName === 'TD' || c.tagName === 'TH'; });
        if (cs.length) out.push(cs.map(cellText).join('\t'));
      });
      return out.join('\n');
    }
    function fields(root) {
      var out = [];
      [].forEach.call(root.querySelectorAll('input,select,textarea'), function (f) {
        if (f.type === 'hidden' || f.type === 'button' || f.type === 'submit' || !vis(f) || f.closest('td,th')) return;
        var l = null;
        if (f.id) { try { l = root.querySelector('label[for="' + CSS.escape(f.id) + '"]'); } catch (e) {} }
        if (!l) { var it = f.closest('.x-form-item,.form-group,.field,li,p'); if (it) l = it.querySelector('label'); }
        if (!l) return;
        var v = f.tagName === 'SELECT' ? (f.options[f.selectedIndex] || {}).text || '' : f.value;
        out.push(l.textContent.replace(/\s+/g, ' ').replace(/\s*[:：]\s*$/, '').trim() + '\t' + String(v).replace(/\s+/g, ' ').trim());
      });
      return out.join('\n');
    }
    function grab(root) { root = root.body || root; return rows(root) + '\n' + fields(root) + '\n=====\n' + root.innerText; }
    function rowInfo(sel) {
      var g = sel.closest('.x-grid3,.x-grid,.x-grid-panel,.x-panel,table') || document;
      var hs = [].map.call(g.querySelectorAll('.x-grid3-hd-inner,.x-column-header-text'), function (h) { return h.textContent.replace(/\s+/g, ' ').trim(); });
      var cs = [].map.call(sel.querySelectorAll('.x-grid3-cell-inner,.x-grid-cell-inner'), function (c) { return c.textContent.replace(/\s+/g, ' ').trim(); });
      if (!hs.length || hs.length !== cs.length) return '';
      var out = [];
      hs.forEach(function (h, i) {
        if (!cs[i]) return;
        if (h.indexOf('ลูกค้า') === 0) out.push('ชื่อลูกค้า\t' + cs[i]);
        if (h.indexOf('ชนิดของ') === 0) out.push('ชนิดของงาน\t' + cs[i]);
      });
      return out.join('\n');
    }
    function docs() {
      var d = [document];
      for (var i = 0; i < frames.length; i++) { try { if (frames[i].document.body) d.push(frames[i].document); } catch (e) {} }
      return d;
    }
    function send(text, target) {
      var f = document.createElement('form');
      f.method = 'POST'; f.action = U; f.target = target; f.style.display = 'none';
      [['token', K], ['mode', M], ['text', text.slice(0, 300000)], ['page', location.href]].forEach(function (p) {
        var x = document.createElement('textarea'); x.name = p[0]; x.value = p[1]; f.appendChild(x);
      });
      B.appendChild(f); f.submit(); f.remove();
    }
    function fire(e, types) {
      types.forEach(function (t) { e.dispatchEvent(new MouseEvent(t, { bubbles: true, cancelable: true, view: window })); });
    }

    var sel = [].filter.call(document.querySelectorAll(
      '.x-grid3-row-selected,.x-grid-row-selected,.x-grid-item-selected,tr.selected,tr.active'), vis)[0];
    if (!sel) { send(docs().map(grab).join('\n=====\n'), '_blank'); return; }

    var no = '';
    [].some.call(sel.querySelectorAll('td,div'), function (c) {
      var s = (c.innerText || '').trim();
      if (/^\d{3,7}$/.test(s)) { no = s; return true; }
      return false;
    });
    if (!no) { alert('อ่านเลขที่งานจากแถวที่เลือกไม่ได้ ให้เปิดหน้ารายละเอียดงานแล้วกดอีกครั้ง'); return; }

    var name = 'jfcal' + Date.now();
    var w = window.open('', name);
    function say(msg) { try { w.document.body.innerHTML = '<p style="font:20px sans-serif;padding:20px">' + msg + '</p>'; } catch (e) {} }
    say('กำลังดึงข้อมูลงาน #' + no + ' จาก JoyFix ...');

    function detail() {
      var ds = docs();
      for (var i = 0; i < ds.length; i++) {
        var labels = [].filter.call(ds[i].querySelectorAll('td,th,div,span,label,b,legend,p'), function (e) {
          var t = (e.textContent || '').trim();
          return t.indexOf('หมายเหตุการทำงาน') === 0 && t.length < 400 && vis(e);
        });
        for (var j = 0; j < labels.length; j++) {
          var root = labels[j];
          if (ds[i] === document) {
            while (root.parentElement && root.parentElement !== B && !root.parentElement.contains(sel)) root = root.parentElement;
            if (root.contains(sel)) continue;
          } else root = ds[i].body;
          var t = grab(root);
          var has = t.indexOf(no) !== -1 || [].some.call(root.querySelectorAll('input'), function (x) { return x.value.trim() === no; });
          if (has) return t;
        }
      }
      return null;
    }

    var info = rowInfo(sel);
    var first = detail();
    if (first) { send(info + '\n' + first, name); return; }

    var btn = [].filter.call(document.querySelectorAll('button,a,span,em,td,div'), function (e) {
      return (e.textContent || '').trim() === 'ดูข้อมูล' && vis(e) &&
        ![].some.call(e.children, function (c) { return (c.textContent || '').trim() === 'ดูข้อมูล'; });
    })[0];
    if (btn) btn = btn.closest('button,a,.x-btn,[role=button]') || btn;
    if (btn) fire(btn, ['mouseover', 'mousedown', 'mouseup', 'click']);
    else fire(sel.querySelector('td,div') || sel, ['mousedown', 'mouseup', 'click', 'dblclick']);

    var start = Date.now(), last = null, triedDbl = !btn;
    var iv = setInterval(function () {
      var t = detail();
      if (t && t === last) { clearInterval(iv); send(info + '\n' + t, name); return; }
      last = t;
      if (!t && !triedDbl && Date.now() - start > 4000) {
        triedDbl = true; fire(sel.querySelector('td,div') || sel, ['mousedown', 'mouseup', 'click', 'dblclick']);
      }
      if (Date.now() - start > 25000) {
        clearInterval(iv);
        say('❌ เปิดหน้ารายละเอียดงาน #' + no + ' ไม่ได้<br>ให้กด "ดูข้อมูล" เองก่อน แล้วกดปุ่มส่งเข้าปฏิทินอีกครั้ง');
      }
    }, 700);
  }.toString() + ')(' + JSON.stringify(url) + ',' + JSON.stringify(token) + ',' + JSON.stringify(mode || '') + ');';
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
  // ใช้ในใบงาน LINE
  request: ['ความต้องการลูกค้า'],
  brand: ['ยี่ห้อ/ลักษณะ'],
  model: ['รุ่นเฉพาะ'],
  receivedAt: ['รับงานเมื่อ'],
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

/** ชื่อพนักงานใส่ได้หลายชื่อคั่นด้วย , เช่น "ยศกร, โอ๊ต" */
function isMyName_(value, names) {
  const v = String(value).replace(/\s+/g, '').toLowerCase();
  return String(names).split(',').some(n => {
    n = n.replace(/\s+/g, '').toLowerCase();
    return n && v.indexOf(n) !== -1;
  });
}

function esc_(s) {
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function escapeRe_(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}
