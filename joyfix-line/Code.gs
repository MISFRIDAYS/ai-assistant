/**
 * JoyFix → LINE OA (โปรเจกต์แยก ไม่เกี่ยวกับ JoyFix → ปฏิทิน)
 * ออกแบบให้ใช้แพ็กเกจฟรีของ LINE ได้ ไม่มีค่าใช้จ่าย
 *
 *   1. ส่งใบงาน: พนักงานกดบุ๊กมาร์ก "LINE ลูกค้า" ที่งานใน JoyFix → ได้ QR ให้ลูกค้าสแกน → ลูกค้ากดส่ง
 *      ระบบตอบกลับด้วยใบงาน (ข้อความตอบกลับ = ฟรี ไม่นับโควตา)
 *   2. แจ้งงานเสร็จ: หน้าเดียวกัน กด "แจ้งลูกค้าว่างานเสร็จ" → ส่งข้อความหาลูกค้า (นับโควตา 1 ข้อความต่อคน)
 *   3. ติดตามงาน: ลูกค้ากดเมนู "ติดตามงาน" ใน LINE → ระบบตอบสถานะ (ข้อความตอบกลับ = ฟรี)
 *   4. แจ้งซ่อมเอง: ลูกค้ากดเมนู "แจ้งซ่อม" → กรอกฟอร์ม → ได้ใบแจ้งซ่อมในแชททันที (ฟรี)
 *      ระบบเตือนพนักงานทางอีเมล/LINE จนกว่าจะรับงาน พนักงานกดบุ๊กมาร์กที่หน้าเปิดงานใหม่ของ JoyFix
 *      → ระบบกรอกฟอร์มให้ → บันทึกใน JoyFix → กดบุ๊กมาร์กที่งานนั้นอีกครั้ง = ลูกค้าได้เลขที่งาน
 *   5. อัปเดตสถานะทีละหลายงาน: กดบุ๊กมาร์กที่หน้ารายการงาน (ไม่ต้องเลือกแถว)
 *
 * กันเสียเงิน: ส่งข้อความแจ้งงานเสร็จได้ไม่เกิน LINE_CONFIG.maxPushPerMonth ต่อเดือน
 * และไม่เกินโควตาที่เหลือของบัญชี ถ้าโควตาหมด ระบบไม่ส่ง (ลูกค้ายังกดเมนูดูสถานะเองได้)
 *
 * ข้อมูลงานและการผูก LINE เก็บใน Google Sheet "JoyFix LINE" ในไดรฟ์ของบัญชีที่ติดตั้ง (สร้างให้เอง)
 * ติดตั้ง: ดู README.md
 */

const CONFIG = {
  // ลิงก์เว็บแอป (ลงท้าย /exec) จาก "ทำให้ใช้งานได้ → จัดการการทำให้ใช้งานได้"
  // ต้องใส่ ไม่งั้นเครื่องอื่นจะเปิดแล้วเจอหน้า Google ไดรฟ์
  webAppUrl: '',
};

function appUrl_() {
  const u = String(CONFIG.webAppUrl || '').trim().replace(/\/u\/\d+\//, '/');
  return u || ScriptApp.getService().getUrl();
}

// ---------------------------------------------------------------------------
// ผู้ดูแล: รันใน script.google.com
// ---------------------------------------------------------------------------

/** แสดงลิงก์หน้า "ผู้ดูแล" (ตั้งค่า LINE + จัดการพนักงาน) อย่าแชร์ลิงก์นี้ */
function adminLink() {
  const url = appUrl_();
  if (!url) {
    Logger.log('ยังไม่ได้ทำให้ใช้งานได้เป็นเว็บแอป: กด "ทำให้ใช้งานได้" → "การทำให้ใช้งานได้รายการใหม่" → เว็บแอป ก่อน');
    return;
  }
  if (!/\/exec$/.test(url)) {
    Logger.log('⚠️ ลิงก์ไม่ได้ลงท้าย /exec: ใส่ URL เว็บแอปใน CONFIG.webAppUrl ก่อน');
  }
  Logger.log('เปิดลิงก์นี้เพื่อตั้งค่า (อย่าแชร์ลิงก์นี้):\n' + url + '?admin=' + adminKey_());
}

/** เปลี่ยนรหัสผู้ดูแล (ถ้าลิงก์ผู้ดูแลหลุด) */
function resetAdminKey() {
  PropertiesService.getScriptProperties().deleteProperty('adminKey');
  adminLink();
}

// ---------------------------------------------------------------------------
// พนักงาน: { token: { name: 'ยศกร' } } แต่ละคนมีบุ๊กมาร์กของตัวเอง ลบชื่อ = บุ๊กมาร์กใช้ไม่ได้ทันที
// ---------------------------------------------------------------------------

function getUsers_() {
  return JSON.parse(PropertiesService.getScriptProperties().getProperty('users') || '{}');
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

/** โค้ดบุ๊กมาร์ก: มีตัวอ่านหน้าจออยู่ในตัว ใช้ได้ทุกเครื่อง */
function bookmarkletFor_(token) {
  const js = collectorJs_(appUrl_(), token)
    .replace(/[ \t]\/\/ [^\n]*/g, '')   // ลบคอมเมนต์ท้ายบรรทัด (ไม่งั้นพอรวมเป็นบรรทัดเดียวโค้ดจะพัง)
    .replace(/\s*\n\s*/g, ' ');
  return 'javascript:' + js + 'void 0;';
}

// ---------------------------------------------------------------------------
// หน้าเว็บ
// ---------------------------------------------------------------------------

function doGet(e) {
  const p = (e && e.parameter) || {};
  if (p.pending) return pendingJsonp_(p);
  if (p.req) return requestFormPage_(p, '');
  const users = getUsers_();
  if (p.setup && users[p.setup]) return setupPage_(p.setup, users[p.setup]);
  if (p.admin && p.admin === adminKey_()) return adminPage_('');
  return page_('JoyFix → LINE', '<p>ระบบพร้อมใช้งาน ขอลิงก์ตั้งค่าของคุณจากผู้ดูแลร้าน</p>');
}

function doPost(e) {
  const p = (e && e.parameter) || {};
  if (p.line) return p.line === lineKey_() ? lineWebhook_(e) : ContentService.createTextOutput('OK');
  if (p.action === 'req_submit') return requestSubmit_(p);
  if (STAFF_ACTIONS.indexOf(p.action) !== -1) return lineStaffAction_(p);
  if (p.action) return adminAction_(p);

  // จากบุ๊กมาร์ก "LINE ลูกค้า"
  if (!getUsers_()[p.token]) {
    return page_('❌ บุ๊กมาร์กนี้ใช้ไม่ได้แล้ว', '<p>ขอลิงก์ตั้งค่าใหม่จากผู้ดูแลร้าน</p>');
  }
  const job = parseJobText(p.text || '');
  let grid = [];
  try { grid = JSON.parse(p.grid || '[]'); } catch (err) { grid = []; }
  // หน้ารายการงาน (ไม่ได้เปิดรายละเอียดงาน): อัปเดตสถานะทุกงานที่เห็นในตาราง
  const isDetail = !!job.jobNo && String(p.text || '').indexOf('หมายเหตุการทำงาน') !== -1;
  if (!isDetail && grid.length && lineReady_()) {
    const r = syncGrid_(grid);
    if (r.seen || !job.jobNo) return syncPage_(p.token, r);
  }
  if (!job.jobNo) {
    return page_('⚠️ ไม่พบเลขที่งาน', '<p>เปิดหน้า <b>รายละเอียดงาน</b> ที่มีเลขที่งานก่อน แล้วกดบุ๊กมาร์กอีกครั้ง</p>' +
      (lineReady_() ? pendingSection_(p.token, null) : '') + debug_(p.text, true));
  }
  job.trackUrl = pickTrackUrl_(job.jobNo, p.links, p.page);
  job.pageText = p.text || '';
  const page = lineStaffPage_(p.token, job, '', '', p.req);
  // ส่งอัตโนมัติหลังบันทึกงานใน JoyFix (ฟอร์มซ่อนในหน้า JoyFix): ไม่ต้องแสดงหน้าเต็ม
  return p.bg ? page_('OK', '') : page;
}

// ---------------------------------------------------------------------------
// หน้าผู้ดูแล
// ---------------------------------------------------------------------------

function adminAction_(p) {
  if (p.admin !== adminKey_()) return page_('❌ ไม่ได้รับอนุญาต', '');
  const users = getUsers_();
  let msg = '';
  if (p.action === 'add') {
    const name = String(p.name || '').trim();
    if (!name) return adminPage_('⚠️ ใส่ชื่อพนักงาน');
    users[Utilities.getUuid().replace(/-/g, '')] = { name: name };
    msg = '✅ เพิ่ม ' + name + ' แล้ว ส่ง "ลิงก์ตั้งค่า" ให้เขาทาง LINE ส่วนตัว';
  } else if (p.action === 'remove' && users[p.token]) {
    msg = '🗑️ ลบ ' + users[p.token].name + ' แล้ว (บุ๊กมาร์กของเขาใช้ไม่ได้ทันที)';
    delete users[p.token];
  } else if (p.action === 'rename' && users[p.token]) {
    users[p.token].name = String(p.name || '').trim() || users[p.token].name;
    msg = '✏️ แก้ชื่อแล้ว';
  } else if (p.action === 'alert') {
    const props = PropertiesService.getScriptProperties();
    props.setProperty('alertEmail', String(p.alertEmail || '').trim());
    props.setProperty('alertLine', p.alertLine ? '1' : '');
    msg = '✅ บันทึกการแจ้งเตือนงานใหม่แล้ว';
  } else if (p.action === 'track_tpl') {
    const t = String(p.trackTpl || '').trim();
    PropertiesService.getScriptProperties().setProperty('trackTpl', /^https?:\/\//.test(t) ? t : '');
    msg = t && !/^https?:\/\//.test(t) ? '❌ ลิงก์ต้องขึ้นต้นด้วย http:// หรือ https://' : '✅ บันทึกลิงก์ใบงาน JoyFix แล้ว';
  } else if (p.action === 'unlink_staff' && users[p.token]) {
    delete users[p.token].lineUserId;
    msg = 'ยกเลิกการผูก LINE ของ ' + users[p.token].name + ' แล้ว';
  } else if (p.action === 'line_channel') {
    const props = PropertiesService.getScriptProperties();
    props.setProperty('lineChannelId', String(p.channelId || '').replace(/\D/g, ''));
    props.setProperty('lineChannelSecret', String(p.channelSecret || '').trim());
    props.deleteProperty('lineToken');
    CacheService.getScriptCache().remove('lineStatelessToken');
    msg = lineInfo_(true) ? '✅ เชื่อม LINE OA แล้ว' : '❌ เชื่อมไม่ได้ ตรวจ Channel ID และความลับแชนแนลอีกครั้ง (คัดลอกด้วยปุ่ม "คัดลอก")';
  } else if (p.action === 'line_token') {
    const t = String(p.lineToken || '').trim();
    PropertiesService.getScriptProperties().setProperty('lineToken', t);
    msg = t && lineInfo_(true) ? '✅ เชื่อม LINE OA แล้ว' : '❌ token ใช้ไม่ได้ คัดลอก Channel access token (long-lived) มาใหม่';
  }
  saveUsers_(users);
  return adminPage_(msg);
}

function adminPage_(msg) {
  const url = appUrl_();
  const key = adminKey_();
  const users = getUsers_();
  const form = (action, fields, button, extra) =>
    '<form method="post" action="' + url + '" target="_top" style="display:inline" ' + (extra || '') + '>' +
    '<input type="hidden" name="admin" value="' + key + '"><input type="hidden" name="action" value="' + action + '">' +
    fields + '<button>' + button + '</button></form>';

  const rows = Object.keys(users).map(t => {
    const u = users[t];
    return '<tr><td>' + form('rename', '<input type="hidden" name="token" value="' + t + '">' +
        '<input name="name" value="' + esc_(u.name) + '" size="10">', '💾') + '</td>' +
      '<td><input value="' + esc_(url + '?setup=' + t) + '" readonly onclick="this.select()" size="22"> ' +
        '<button onclick="copy(this.previousElementSibling)">คัดลอก</button></td>' +
      '<td>' + (u.lineUserId ? '✅ ผูกแล้ว ' + form('unlink_staff', '<input type="hidden" name="token" value="' + t + '">', 'ยกเลิก')
        : 'ส่งข้อความ <b>พนักงาน ' + staffCode_(t) + '</b> หา LINE OA') + '</td>' +
      '<td>' + form('remove', '<input type="hidden" name="token" value="' + t + '">', 'ลบ',
        'onsubmit="return confirm(\'ลบ ' + esc_(u.name) + '?\')"') + '</td></tr>';
  }).join('');

  return page_('⚙️ JoyFix → LINE: ผู้ดูแล',
    (msg ? '<p style="background:#eef;padding:8px">' + esc_(msg) + '</p>' : '') +
    lineAdminSection_(form) +
    '<h3>👥 พนักงาน</h3>' +
    '<table border="1" cellpadding="6" style="border-collapse:collapse;width:100%">' +
    '<tr><th>ชื่อ</th><th>ลิงก์ตั้งค่า (ส่งให้พนักงาน)</th><th>LINE รับแจ้งเตือน</th><th></th></tr>' +
    (rows || '<tr><td colspan="4">ยังไม่มีพนักงาน</td></tr>') + '</table>' +
    '<p>' + form('add', 'เพิ่มพนักงาน: <input name="name" placeholder="ชื่อ"> ', 'เพิ่ม') + '</p>' +
    '<p>เพิ่มชื่อ → กด "คัดลอก" ลิงก์ตั้งค่า → ส่งให้เขาทาง LINE <b>ส่วนตัว</b> → เขาเปิดลิงก์แล้วสร้างบุ๊กมาร์ก</p>' +
    '<p>อยากให้พนักงานได้แจ้งเตือนงานใหม่ทาง LINE: ให้เขาเพิ่มเพื่อน LINE OA ของร้าน แล้วส่งข้อความตามช่อง "LINE รับแจ้งเตือน"</p>' +
    alertAdminSection_(form) +
    '<h3>🔗 ลิงก์ใบงาน / ติดตามสถานะของ JoyFix</h3>' +
    '<p>ปกติระบบอ่านลิงก์จากหน้ารายละเอียดงานใน JoyFix เอง ถ้าลิงก์ของ JoyFix เป็นแบบเดียวกันทุกงาน ' +
      'ใส่ไว้ที่นี่ได้ โดยพิมพ์ <b>{no}</b> แทนเลขที่งาน (แม่นกว่า)</p>' +
    form('track_tpl', '<input name="trackTpl" size="44" placeholder="https://.../track?job={no}" value="' +
      esc_(PropertiesService.getScriptProperties().getProperty('trackTpl') || '') + '"> ', 'บันทึก') +
    '<p style="color:#a00">ลิงก์หน้านี้เป็นของผู้ดูแลเท่านั้น อย่าแชร์</p>' + copyScript_());
}

function lineAdminSection_(form) {
  const info = lineReady_() ? lineInfo_() : null;
  const quota = info ? lineQuota_() : null;
  return '<h3>💬 LINE OA</h3>' +
    '<p>สถานะ: ' + (info ? '✅ เชื่อมแล้ว: <b>' + esc_(info.displayName) + '</b> (' + esc_(info.basicId) + ')' : '❌ ยังไม่ได้เชื่อม') + '</p>' +
    (quota ? '<p>ข้อความแจ้งงานเสร็จเดือนนี้: ใช้ไป ' + quota.used + ' / ' + quota.limit + ' (เกินนี้ระบบไม่ส่ง = ไม่เสียเงิน)</p>' : '') +
    form('line_channel', '<p><b>วิธีง่าย:</b> LINE OA Manager → ตั้งค่า → Messaging API → กด "คัดลอก" มาวาง</p>' +
      '<p>แชนแนล ID <input name="channelId" size="14" inputmode="numeric"> ' +
      'ความลับแชนแนล <input name="channelSecret" type="password" size="24"></p>', 'บันทึก') +
    '<details><summary>หรือใช้ Channel access token (long-lived) จาก LINE Developers</summary>' +
    form('line_token', '<p><input name="lineToken" type="password" size="28"></p>', 'บันทึก token') + '</details>' +
    webhookStatus_() +
    '<p>Webhook URL (วางใน LINE OA Manager → ตั้งค่า → Messaging API → ลิงก์ Webhook):</p>' +
    '<input value="' + esc_(lineWebhookUrl_()) + '" readonly onclick="this.select()" size="40"> ' +
    '<button onclick="copy(this.previousElementSibling)">คัดลอก</button>' +
    (info ? '<p><a href="' + lineDb_().getUrl() + '" target="_blank">📊 เปิด Google Sheet ข้อมูลงานและลูกค้า LINE</a></p>' +
      '<p>คำขอแจ้งซ่อมที่รอรับงาน: <b>' + pendingReqs_().length + '</b> รายการ' +
      (reminderInstalled_() ? '' : ' <span style="color:#a00">⚠️ ยังไม่ได้เปิดตัวเตือน: รัน lineSetup ใน script.google.com</span>') + '</p>' : '');
}

function alertAdminSection_(form) {
  const props = PropertiesService.getScriptProperties();
  const staffLine = Object.keys(getUsers_()).filter(t => getUsers_()[t].lineUserId).length;
  return '<h3>🔔 แจ้งเตือนเมื่อลูกค้าแจ้งซ่อมทาง LINE</h3>' +
    form('alert',
      '<p>อีเมลรับแจ้งเตือน (ฟรี, หลายอีเมลคั่นด้วย ,)<br><input name="alertEmail" size="36" value="' +
        esc_(props.getProperty('alertEmail') || '') + '"></p>' +
      '<p><label><input type="checkbox" name="alertLine" value="1"' + (props.getProperty('alertLine') ? ' checked' : '') +
        '> ส่งแจ้งเตือนเข้า LINE พนักงานที่ผูกไว้ (' + staffLine + ' คน) — นับโควตาข้อความ 1 ข้อความต่อพนักงาน 1 คน ' +
        'และหยุดส่งเมื่อโควตาเหลือไม่ถึง ' + LINE_CONFIG.staffAlertReserve + ' (เก็บไว้แจ้งลูกค้า)</label></p>', 'บันทึก') +
    '<p style="color:#666">ถ้ายังไม่มีใครรับงานภายใน ' + LINE_CONFIG.remindAfterMin + ' นาที ระบบเตือนซ้ำทุก ' +
      LINE_CONFIG.remindEveryMin + ' นาที (ช่วง ' + LINE_CONFIG.remindHours[0] + ':00–' + LINE_CONFIG.remindHours[1] + ':00)</p>';
}

function setupPage_(token, user) {
  return page_('💬 ตั้งค่าบุ๊กมาร์ก "LINE ลูกค้า" ของ ' + esc_(user.name),
    '<ol><li><b>สร้างบุ๊กมาร์กใน Chrome</b><ol>' +
      '<li>กด "คัดลอกโค้ดบุ๊กมาร์ก" ด้านล่าง</li>' +
      '<li>กด ⭐ บุ๊กมาร์กหน้านี้ → แก้ไข → ชื่อ <b>LINE ลูกค้า</b> → ลบ URL เดิม แล้ววางโค้ดที่คัดลอก → บันทึก</li></ol>' +
      '<textarea readonly rows="4" style="width:100%" onclick="this.select()">' + esc_(bookmarkletFor_(token)) + '</textarea>' +
      '<button style="font-size:18px" onclick="copy(this.previousElementSibling)">📋 คัดลอกโค้ดบุ๊กมาร์ก</button></li>' +
    '<li><b>ใช้งาน</b>: ใน JoyFix แตะเลือกแถวงานในรายการ (หรือเปิดหน้ารายละเอียดงาน) →<ul>' +
      '<li>คอมพิวเตอร์: กดบุ๊กมาร์ก "LINE ลูกค้า"</li>' +
      '<li>มือถือ/แท็บเล็ต: แตะช่องที่อยู่ → พิมพ์ <b>LINE ลูกค้า</b> → แตะรายการที่มี ⭐</li></ul>' +
      'รับงาน: ให้ลูกค้าสแกน QR / งานเสร็จ: กด "แจ้งลูกค้าว่างานเสร็จ"</li>' +
    '<li><b>ลูกค้าแจ้งซ่อมทาง LINE</b>: เปิดหน้าเปิดงานใหม่ใน JoyFix (ฟอร์มว่าง) → กดบุ๊กมาร์ก → เลือกคำขอ → ระบบกรอกให้ ' +
      '→ ตรวจแล้วบันทึกใน JoyFix → เปิดงานที่เพิ่งบันทึก → กดบุ๊กมาร์กอีกครั้ง ลูกค้าจะได้เลขที่งานใน LINE</li>' +
    '<li><b>อัปเดตสถานะให้ลูกค้าเห็น</b>: ที่หน้ารายการงาน (ไม่ต้องเลือกแถว) กดบุ๊กมาร์ก = อัปเดตทุกงานที่เห็นในตาราง</li></ol>' +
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
 *   - อยู่หน้าเปิดงานใหม่ (ช่องชื่อลูกค้ายังว่าง): ถามรายการคำขอแจ้งซ่อมจาก LINE แล้วแสดงกล่องให้เลือกกรอกลงฟอร์ม
 *   - อยู่หน้ารายการงานและเลือกแถวไว้: กด "ดูข้อมูล" ให้เอง รอหน้ารายละเอียดโหลด แล้วอ่านเฉพาะหน้าต่างนั้น
 *   - อยู่หน้ารายละเอียดงาน (ไม่มีแถวที่เลือก): อ่านทั้งหน้า + ตารางรายการงาน (ใช้อัปเดตสถานะหลายงาน)
 * อ่านตารางทีละแถว/ทีละช่อง (รวมค่าในช่องกรอก/ตัวเลือก) ต่อด้วยข้อความทั้งส่วน
 */
function collectorJs_(url, token) {
  return '(' + function (U, K) {
    var B = document.body;
    var HK = 'jfline_req';
    function vis(e) { return !!(e.offsetParent || e.getClientRects().length); }
    function txt(e) { return (e.textContent || '').replace(/\s+/g, ' ').trim(); }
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
      var hs = [].map.call(g.querySelectorAll('.x-grid3-hd-inner,.x-column-header-text'), txt);
      var cs = [].map.call(sel.querySelectorAll('.x-grid3-cell-inner,.x-grid-cell-inner'), txt);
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
    function grids() {
      var out = [];
      docs().forEach(function (d) {
        [].forEach.call(d.querySelectorAll('.x-grid3,.x-panel.x-grid'), function (g) {
          if (!vis(g)) return;
          var hs = [].map.call(g.querySelectorAll('.x-grid3-hd-inner,.x-column-header-text'), txt);
          if (!hs.length) return;
          var rs = [];
          [].forEach.call(g.querySelectorAll('.x-grid3-row,.x-grid-row'), function (r) {
            var cs = [].map.call(r.querySelectorAll('.x-grid3-cell-inner,.x-grid-cell-inner'), txt);
            if (cs.length === hs.length) rs.push(cs);
          });
          if (rs.length) out.push({ h: hs, r: rs.slice(0, 300) });
        });
      });
      return out.length ? JSON.stringify(out).slice(0, 200000) : '';
    }
    function hint() {
      try {
        var h = JSON.parse(localStorage.getItem(HK) || 'null');
        return h && Date.now() - h.t < 6 * 3600000 ? h.id : '';
      } catch (e) { return ''; }
    }
    function links() {
      var out = [];
      docs().forEach(function (d) {
        [].forEach.call(d.querySelectorAll('a[href],img[src],iframe[src],input'), function (e) {
          var u = e.tagName === 'INPUT' ? e.value : (e.href || e.src);
          if (/^https?:\/\//i.test(u || '') && out.indexOf(u) === -1) out.push(u);
        });
        ((d.body && d.body.innerText) || '').replace(/https?:\/\/[^\s"'<>]+/g, function (u) {
          if (out.indexOf(u) === -1) out.push(u);
          return u;
        });
      });
      return JSON.stringify(out.slice(0, 300));
    }
    function send(text, target, grid, extra) {
      var f = document.createElement('form');
      f.method = 'POST'; f.action = U; f.target = target; f.style.display = 'none';
      [['token', K], ['text', text.slice(0, 300000)], ['page', location.href], ['req', hint()], ['grid', grid || ''],
        ['links', links()]].concat(extra || []).forEach(function (p) {
        var x = document.createElement('textarea'); x.name = p[0]; x.value = p[1]; f.appendChild(x);
      });
      B.appendChild(f); f.submit(); f.remove();
    }
    function fire(e, types) {
      types.forEach(function (t) { e.dispatchEvent(new MouseEvent(t, { bubbles: true, cancelable: true, view: window })); });
    }
    function selected() {
      return [].filter.call(document.querySelectorAll(
        '.x-grid3-row-selected,.x-grid-row-selected,.x-grid-item-selected,tr.selected,tr.active'), vis)[0];
    }

    /* ---------- กรอกคำขอแจ้งซ่อมจาก LINE ลงฟอร์มเปิดงานใหม่ ---------- */
    /* [ค่าในคำขอ, ชื่อที่แสดง, ป้ายช่องใน JoyFix] ป้ายเทียบแบบตัดช่องว่าง : * ( ) ออก */
    var FULLNAME = ['ชื่อ-นามสกุล', 'ชื่อ - นามสกุล', 'ชื่อลูกค้า'];
    var MAP = [
      ['first', 'ชื่อ', ['ชื่อ']],
      ['last', 'นามสกุล', ['นามสกุล']],
      ['phone', 'มือถือ', ['โทรศัพท์(มือถือ)', 'มือถือ', 'เบอร์มือถือ', 'เบอร์โทร', 'เบอร์โทรศัพท์', 'โทรศัพท์']],
      ['address', 'ที่อยู่', ['ที่อยู่']],
      ['device', 'ชนิดของงาน', []],
      ['brand', 'ยี่ห้อ', ['ยี่ห้อ/ลักษณะ', 'ยี่ห้อ']],
      ['model', 'รุ่น', ['รุ่นเฉพาะ', 'รุ่น']],
      ['sn', 'SN', ['SN', 'S/N', 'SerialNo', 'SerialNumber', 'Serial', 'หมายเลขเครื่อง']],
      ['symptom', 'ความต้องการลูกค้า', ['ความต้องการลูกค้า', 'อาการเสีย', 'อาการ']],
      ['extra', 'รายละเอียดอื่นๆ', ['รายละเอียดอื่นๆ', 'รายละเอียดอื่น ๆ'], true]
    ];
    function norm(s) { return String(s || '').replace(/[\s:：*()（）]+/g, ''); }
    function labelOf(f, d) {
      var l = null;
      if (f.id) { try { l = d.querySelector('label[for="' + CSS.escape(f.id) + '"]'); } catch (e) {} }
      if (!l) { var it = f.closest('.x-form-item,.form-group,.field'); if (it) l = it.querySelector('label'); }
      if (l) return norm(l.textContent);
      var td = f.closest('td');
      if (td) {
        var p = td.previousElementSibling;
        while (p && !norm(p.textContent)) p = p.previousElementSibling;
        if (p) return norm(p.textContent);
      }
      return norm(f.getAttribute('placeholder'));
    }
    function inputs() {
      var out = [];
      docs().forEach(function (d) {
        [].forEach.call(d.querySelectorAll('input,textarea'), function (f) {
          var t = (f.getAttribute('type') || 'text').toLowerCase();
          if (f.tagName === 'INPUT' && ['text', 'tel', 'search', 'email', 'number'].indexOf(t) === -1) return;
          if (!vis(f) || f.readOnly || f.disabled) return;
          out.push({ el: f, label: labelOf(f, d) });
        });
      });
      return out;
    }
    function find(list, labels) {
      var i, j, L;
      for (i = 0; i < labels.length; i++) {
        L = norm(labels[i]);
        for (j = 0; j < list.length; j++) if (!list[j].used && list[j].label === L) return list[j];
      }
      for (i = 0; i < labels.length; i++) {
        L = norm(labels[i]);
        for (j = 0; j < list.length; j++) if (!list[j].used && list[j].label && list[j].label.indexOf(L) === 0) return list[j];
      }
      return null;
    }
    function setVal(f, v) {
      var proto = f.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      try { Object.getOwnPropertyDescriptor(proto, 'value').set.call(f, v); } catch (e) { f.value = v; }
      ['focus', 'input', 'change', 'keyup', 'blur'].forEach(function (t) {
        try { f.dispatchEvent(new Event(t, { bubbles: true })); } catch (e) {}
      });
    }
    function editorFor(labels) {
      var want = labels.map(norm), hit = null;
      docs().some(function (d) {
        [].some.call(d.querySelectorAll('label,div,span,td,legend'), function (e) {
          if (e.children.length > 1 || want.indexOf(norm(e.textContent)) === -1 || !vis(e)) return false;
          var boxEl = e.parentElement;
          for (var k = 0; k < 4 && boxEl && !hit; k++, boxEl = boxEl.parentElement) {
            [].some.call(boxEl.querySelectorAll('iframe'), function (fr) {
              if (!(e.compareDocumentPosition(fr) & 4)) return false;
              try { if (fr.contentDocument && fr.contentDocument.body) { hit = fr; return true; } } catch (x) {}
              return false;
            });
          }
          return !!hit;
        });
        return !!hit;
      });
      return hit ? { frame: hit, body: hit.contentDocument.body } : null;
    }
    function setEditor(ed, v) {
      var html = String(v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\n/g, '<br>');
      ed.body.innerHTML = html;
      var ta = ed.frame.parentElement && ed.frame.parentElement.querySelector('textarea');
      if (ta) ta.value = html;
      try { ed.body.dispatchEvent(new Event('input', { bubbles: true })); } catch (e) {}
      try { ed.body.dispatchEvent(new KeyboardEvent('keyup', { bubbles: true })); } catch (e) {}
    }
    function copy(v) {
      var t = document.createElement('textarea');
      t.value = v; t.style.cssText = 'position:fixed;top:0;left:0;opacity:0';
      B.appendChild(t); t.select();
      var ok = false;
      try { ok = document.execCommand('copy'); } catch (e) {}
      t.remove();
      if (!ok && navigator.clipboard) navigator.clipboard.writeText(v);
    }
    function el(tag, css, text) {
      var e = document.createElement(tag);
      if (css) e.style.cssText = css;
      if (text != null) e.textContent = text;
      return e;
    }
    function btn(label, primary, fn) {
      var b = el('button', 'font:15px sans-serif;margin:6px 6px 0 0;padding:6px 12px;border-radius:6px;cursor:pointer;' +
        (primary ? 'background:#06c755;color:#fff;border:0' : 'background:#fff;color:#333;border:1px solid #aaa'), label);
      b.type = 'button';
      b.onclick = function (ev) { ev.preventDefault(); ev.stopPropagation(); fn(); };
      return b;
    }
    function box() {
      var o = document.getElementById('jfl-box');
      if (o) o.remove();
      o = el('div', 'position:fixed;top:10px;right:10px;width:360px;max-width:94vw;max-height:88vh;overflow:auto;' +
        'z-index:2147483647;background:#fff;border:2px solid #06c755;border-radius:10px;' +
        'box-shadow:0 4px 24px rgba(0,0,0,.35);font:14px/1.45 sans-serif;color:#222;padding:12px;text-align:left');
      o.id = 'jfl-box';
      B.appendChild(o);
      return o;
    }
    function overlay(items) {
      var o = box();
      o.appendChild(el('div', 'font-weight:bold;font-size:16px', '📥 คำขอแจ้งซ่อมจาก LINE (' + items.length + ')'));
      o.appendChild(el('div', 'color:#666;font-size:12px;margin-bottom:4px', 'เลือกคำขอ ระบบจะกรอกลงฟอร์มเปิดงานนี้ให้'));
      items.forEach(function (it) {
        var c = el('div', 'border-top:1px solid #ddd;padding:8px 0');
        c.appendChild(el('div', 'font-weight:bold', '#' + it.id + '  ' + it.name + '  ' + it.phone));
        c.appendChild(el('div', 'color:#444', [it.device, it.brand, it.model, it.symptom].filter(Boolean).join(' · ')));
        c.appendChild(el('div', 'color:#999;font-size:12px', (it.service ? it.service + ' · ' : '') + 'แจ้งเมื่อ ' + it.at));
        c.appendChild(btn('กรอกลงฟอร์มนี้', true, function () { fill(it); }));
        o.appendChild(c);
      });
      o.appendChild(btn('ปิด', false, function () { o.remove(); }));
      o.appendChild(btn('ส่งข้อมูลหน้านี้ตามปกติ', false, function () { o.remove(); start(); }));
    }
    function fill(it) {
      try { localStorage.setItem(HK, JSON.stringify({ id: it.id, t: Date.now() })); } catch (e) {}
      var list = inputs(), o = box(), filled = 0;
      o.appendChild(el('div', 'font-weight:bold;font-size:16px', '#' + it.id + ' ' + it.name));
      var tb = el('div', 'margin:6px 0');
      // ฟอร์มที่มีช่องชื่อ-นามสกุลช่องเดียว: ใส่ชื่อเต็ม ไม่แยก
      var full = find(list, FULLNAME), rows = MAP;
      if (full) rows = [['name', 'ชื่อลูกค้า', FULLNAME]].concat(MAP.slice(2));
      rows.forEach(function (m) {
        var v = it[m[0]];
        if (!v) return;
        var f = find(list, m[2]), status, ed = null;
        if (f) f.used = true;
        if (!f && m[3]) ed = editorFor(m[2]);
        if (f && !String(f.el.value).trim()) { setVal(f.el, v); filled++; status = '✅'; }
        else if (ed && !(ed.body.innerText || '').trim()) { setEditor(ed, v); filled++; status = '✅'; }
        else status = f || ed ? '⚠️ มีค่าเดิม' : '✍️ กรอกเอง';
        var r = el('div', 'display:flex;gap:6px;align-items:flex-start;border-top:1px solid #eee;padding:4px 0');
        r.appendChild(el('div', 'flex:0 0 92px;color:#666', m[1]));
        r.appendChild(el('div', 'flex:1;word-break:break-word', v));
        r.appendChild(el('div', 'flex:0 0 auto;font-size:12px', status));
        var b = btn('คัดลอก', false, function () { copy(v); b.textContent = 'คัดลอกแล้ว'; });
        b.style.margin = '0'; b.style.padding = '2px 6px'; b.style.fontSize = '12px';
        r.appendChild(b);
        tb.appendChild(r);
      });
      o.appendChild(tb);
      o.appendChild(el('div', 'background:#f1fbf4;padding:8px;border-radius:6px',
        'กรอกให้ ' + filled + ' ช่อง ช่องที่เหลือกด "คัดลอก" แล้ววางเอง → ตรวจ แล้วกดบันทึกใน JoyFix'));
      var st = el('div', 'margin-top:8px;padding:8px;border-radius:6px;background:#fff8e1',
        '⏳ รอบันทึกใน JoyFix... ได้เลขที่งานแล้วระบบส่งใบงานให้ลูกค้าทาง LINE เอง (เปิดหน้านี้ไว้)');
      o.appendChild(st);
      // กล่องย่อลงมุมล่างขวา ไม่บังฟอร์ม/ปุ่มบันทึกของ JoyFix (แตะเพื่อขยาย)
      var mini = false, tog = btn('ย่อ', false, function () {
        mini = !mini;
        [].forEach.call(o.children, function (c) { if (c !== st && c !== tog) c.style.display = mini ? 'none' : ''; });
        o.style.top = mini ? 'auto' : '10px'; o.style.bottom = mini ? '10px' : 'auto';
        o.style.width = mini ? '260px' : '360px';
        tog.textContent = mini ? 'ขยาย' : 'ย่อ';
      });
      o.appendChild(tog);
      o.appendChild(btn('ปิด', false, function () { stop = true; o.remove(); }));
      tog.onclick({ preventDefault: function () {}, stopPropagation: function () {} });
      var before = jobNoOnPage(), t0 = Date.now(), stop = false;
      var iv = setInterval(function () {
        if (stop || Date.now() - t0 > 20 * 60000) { clearInterval(iv); return; }
        var no = jobNoOnPage();
        if (!no || no === before || !hasPhone(it.phone)) return;
        clearInterval(iv);
        autoSend(no, it, st);
      }, 1500);
    }
    function jobNoOnPage() {
      var no = '';
      inputsAll().some(function (x) {
        if (/^(เลขที่งาน|หมายเลขงาน|เลขที่ใบงาน)/.test(x.label) && /^\d{3,7}$/.test(String(x.el.value).trim())) {
          no = String(x.el.value).trim(); return true;
        }
        return false;
      });
      if (no) return no;
      docs().some(function (d) {
        var m = ((d.body && d.body.innerText) || '').match(/(?:เลขที่งาน|หมายเลขงาน|เลขที่ใบงาน)\s*[:：]?\s*(?:[A-Z0-9]{6,}\s*)?#?\s*(\d{3,7})(?!\d)/);
        if (m) no = m[1];
        return !!m;
      });
      return no;
    }
    function hasPhone(p) {
      var tail = String(p || '').replace(/\D/g, '').slice(-9);
      if (tail.length < 9) return true;
      var all = docs().map(function (d) { return (d.body && d.body.innerText) || ''; }).join(' ') + ' ' +
        inputsAll().map(function (x) { return x.el.value; }).join(' ');
      return all.replace(/\D/g, '').indexOf(tail) !== -1;
    }
    function autoSend(no, it, st) {
      st.textContent = '📤 ได้เลขที่งาน #' + no + ' กำลังส่งใบงานให้ลูกค้า...';
      var name = 'jflbg' + Date.now();
      var fr = document.createElement('iframe');
      fr.name = name; fr.style.display = 'none';
      B.appendChild(fr);
      send(docs().map(grab).join('\n=====\n'), name, '', [['bg', '1']]);
      var tries = 0;
      (function check() {
        jsonp({ reqId: it.id }, function (d) {
          var r = d && d.req;
          if (r && r.linked) {
            st.style.background = '#e8f8ee';
            st.textContent = '✅ ส่งใบงาน #' + (r.jobNo || no) + ' ให้ลูกค้าทาง LINE แล้ว' +
              (r.trackUrl ? ' (ลิงก์ใบงานของ JoyFix)' : ' — ⚠️ ไม่พบลิงก์ใบงานของ JoyFix ในหน้านี้ ' +
                'เปิดงาน #' + no + ' แล้วกดบุ๊กมาร์กเพื่อใส่ลิงก์');
            try { localStorage.removeItem(HK); } catch (e) {}
            setTimeout(function () { fr.remove(); }, 5000);
          } else if (++tries < 12) setTimeout(check, 2500);
          else {
            st.style.background = '#fdecea';
            st.textContent = '⚠️ ยังส่งไม่ได้ (เบอร์ในงานอาจไม่ตรงกับคำขอ) เปิดงาน #' + no +
              ' แล้วกดบุ๊กมาร์ก LINE ลูกค้า เพื่อผูกเอง';
          }
        });
      })();
    }
    function inputsAll() {
      var out = [];
      docs().forEach(function (d) {
        [].forEach.call(d.querySelectorAll('input,textarea'), function (f) {
          if (f.type === 'hidden' || !vis(f)) return;
          out.push({ el: f, label: labelOf(f, d) });
        });
      });
      return out;
    }
    function jsonp(params, done) {
      var cb = 'jflcb' + Date.now() + Math.floor(Math.random() * 1000), fin = false, s = document.createElement('script');
      function end(d) {
        if (fin) return;
        fin = true;
        try { delete window[cb]; } catch (e) { window[cb] = null; }
        s.remove();
        done(d);
      }
      window[cb] = function (d) { end(d); };
      s.onerror = function () { end(null); };
      var q = '?pending=' + encodeURIComponent(K) + '&cb=' + cb;
      for (var k in params) q += '&' + k + '=' + encodeURIComponent(params[k]);
      s.src = U + q;
      (document.head || B).appendChild(s);
      setTimeout(function () { end(null); }, 8000);
    }
    function fail(msg) {
      var o = box();
      o.appendChild(el('div', 'margin-bottom:6px', msg));
      o.appendChild(btn('ส่งข้อมูลหน้านี้ตามปกติ', true, function () { o.remove(); start(); }));
      o.appendChild(btn('ปิด', false, function () { o.remove(); }));
    }

    /* ---------- อ่านงานแล้วส่งไปที่ระบบ (แบบเดิม) ---------- */
    function start() {
      var sel = selected();
      if (!sel) { send(docs().map(grab).join('\n=====\n'), '_blank', grids()); return; }

      var no = '';
      [].some.call(sel.querySelectorAll('td,div'), function (c) {
        var s = (c.innerText || '').trim();
        if (/^\d{3,7}$/.test(s)) { no = s; return true; }
        return false;
      });
      if (!no) { alert('อ่านเลขที่งานจากแถวที่เลือกไม่ได้ ให้เปิดหน้ารายละเอียดงานแล้วกดอีกครั้ง'); return; }

      var name = 'jfline' + Date.now();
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

      var btn0 = [].filter.call(document.querySelectorAll('button,a,span,em,td,div'), function (e) {
        return (e.textContent || '').trim() === 'ดูข้อมูล' && vis(e) &&
          ![].some.call(e.children, function (c) { return (c.textContent || '').trim() === 'ดูข้อมูล'; });
      })[0];
      if (btn0) btn0 = btn0.closest('button,a,.x-btn,[role=button]') || btn0;
      if (btn0) fire(btn0, ['mouseover', 'mousedown', 'mouseup', 'click']);
      else fire(sel.querySelector('td,div') || sel, ['mousedown', 'mouseup', 'click', 'dblclick']);

      var t0 = Date.now(), last = null, triedDbl = !btn0;
      var iv = setInterval(function () {
        var t = detail();
        if (t && t === last) { clearInterval(iv); send(info + '\n' + t, name); return; }
        last = t;
        if (!t && !triedDbl && Date.now() - t0 > 4000) {
          triedDbl = true; fire(sel.querySelector('td,div') || sel, ['mousedown', 'mouseup', 'click', 'dblclick']);
        }
        if (Date.now() - t0 > 25000) {
          clearInterval(iv);
          say('❌ เปิดหน้ารายละเอียดงาน #' + no + ' ไม่ได้<br>ให้กด "ดูข้อมูล" เองก่อน แล้วกดบุ๊กมาร์ก LINE ลูกค้า อีกครั้ง');
        }
      }, 700);
    }

    /* ---------- เริ่ม: ฟอร์มเปิดงานใหม่ที่ยังว่าง = ถามคำขอจาก LINE ก่อน ---------- */
    var nameBox = find(inputs(), FULLNAME.concat(['ชื่อ']));
    if (selected() || !nameBox || String(nameBox.el.value).trim()) { start(); return; }
    jsonp({}, function (d) {
      var items = d && d.items ? d.items : null;
      if (items === null) fail('โหลดคำขอแจ้งซ่อมจาก LINE ไม่ได้ (เน็ตช้าหรือหน้า JoyFix บล็อก) กดส่งข้อมูลหน้านี้ แล้วดูรายการคำขอในหน้าที่เปิดขึ้น');
      else if (!items.length) fail('ยังไม่มีคำขอแจ้งซ่อมจาก LINE ที่รอรับงาน');
      else overlay(items);
    });
  }.toString() + ')(' + JSON.stringify(url) + ',' + JSON.stringify(token) + ');';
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
  request: ['ความต้องการลูกค้า'],
  brand: ['ยี่ห้อ/ลักษณะ'],
  model: ['รุ่นเฉพาะ'],
  receivedAt: ['รับงานเมื่อ'],
  phone: ['โทรศัพท์ (มือถือ)', 'โทรศัพท์(มือถือ)', 'มือถือ', 'โทรศัพท์มือถือ', 'เบอร์โทรศัพท์', 'เบอร์โทร', 'โทรศัพท์'],
  sn: ['SN', 'S/N', 'Serial No', 'Serial Number'],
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
  Object.keys(FIELD_LABELS).forEach(k => { job[k] = k === 'phone' ? '' : findField_(text, FIELD_LABELS[k]); });
  // เบอร์: ป้ายแรกที่ได้ตัวเลขครบ (กันได้คำว่า "(มือถือ)" หรือช่องว่าง)
  FIELD_LABELS.phone.some(l => {
    const d = phoneDigits_(findField_(text, [l]));
    if (/^0\d{8,9}$/.test(d)) job.phone = d;
    return !!job.phone;
  });
  // ใบงาน JoyFix (หน้าพิมพ์): "หมายเลขงาน ITMBCH442XPC863581 #13503"
  if (!/^\d{3,7}$/.test(job.jobNo)) {
    const m = text.match(/(?:หมายเลขงาน|เลขที่งาน)\s*[:：]?\s*(?:[A-Z0-9]{6,}\s*)?#\s*(\d{3,7})(?!\d)/);
    if (m) job.jobNo = m[1];
  }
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

/** แสดงข้อความที่บุ๊กมาร์กส่งมา (ใช้หาสาเหตุเวลาอ่านบางช่องไม่ได้) */
function debug_(text, open) {
  const cells = String(text || '').split(/[\n\t]/).map(s => s.trim()).filter(Boolean).slice(0, 150);
  return '<details' + (open ? ' open' : '') + ' style="margin-top:24px;color:#555"><summary>ข้อความที่อ่านได้จากหน้า JoyFix (' +
    cells.length + ' ช่องแรก) — ถ้าข้อมูลไม่ครบ แคปส่วนนี้ส่งให้คนช่วยปรับ</summary><ol style="font-size:13px">' +
    cells.map(c => '<li>' + esc_(c.slice(0, 200)) + '</li>').join('') + '</ol></details>';
}

function page_(title, body) {
  return HtmlService.createHtmlOutput(
    '<meta name="viewport" content="width=device-width,initial-scale=1">' +
    '<style>body{font-family:sans-serif;padding:16px;max-width:720px;margin:auto}' +
    'th{text-align:left;vertical-align:top;padding:4px 12px 4px 0;white-space:nowrap}td{padding:4px 0}' +
    'button{font-size:16px;padding:8px 16px}</style>' +
    '<h2>' + title + '</h2>' + body).setTitle('JoyFix → LINE');
}

// ===========================================================================
// LINE
// ===========================================================================

const LINE_CONFIG = {
  // จำนวนข้อความแจ้งงานเสร็จสูงสุดต่อเดือน (แพ็กเกจฟรีของ LINE ไทย = 300)
  maxPushPerMonth: 300,

  // คำที่ปุ่มเมนู "ติดตามงาน" ส่งมา (ตั้งในริชเมนูของ LINE OA ให้ตรงกัน)
  trackKeywords: ['ติดตามงาน', 'สถานะงาน'],

  // ข้อความแจ้งงานเสร็จ ({no} {type} {fee} แทนด้วยข้อมูลงาน)
  doneMessage: '✅ งาน #{no} {type} ซ่อมเสร็จแล้ว พร้อมรับเครื่องครับ{fee}\nกดเมนู "ติดตามงาน" เพื่อดูรายละเอียดได้ตลอดครับ',

  // สถานะที่แสดงให้ลูกค้าเมื่อพนักงานกดแจ้งงานเสร็จ
  doneStatus: 'ซ่อมเสร็จแล้ว พร้อมรับเครื่อง',

  // ---- ลูกค้าแจ้งซ่อมเองทาง LINE ----
  // คำที่ปุ่มเมนู "แจ้งซ่อม" ส่งมา
  requestKeywords: ['แจ้งซ่อม', 'แจ้งงาน', 'แจ้งงานซ่อม'],

  // iPad / คอมพิวเตอร์ ไม่แสดงริชเมนู: ลูกค้าพิมพ์คำเหล่านี้ = ได้ปุ่มเมนูในแชทแทน
  menuKeywords: ['0', '๐', 'เมนู', 'menu'],
  shopPhone: '0815916749',   // ปุ่ม "โทรหาร้าน" (ว่าง = ไม่แสดงปุ่ม)
  mapUrl: '',                // ปุ่ม "แผนที่ร้าน" ลิงก์ Google Maps (ว่าง = ไม่แสดงปุ่ม)

  // รูปแบบบริการให้ลูกค้าเลือกในฟอร์ม (อันแรก = ค่าเริ่มต้น / อันที่มีคำว่า "ไป" ระบบจะถามที่อยู่)
  services: ['นำเครื่องมาที่ร้าน', 'ให้ช่างไปที่บ้าน/หน้างาน', 'ให้ร้านไปรับเครื่อง'],

  // พนักงานผูกคำขอกับงานใน JoyFix แล้ว: ส่งเลขที่งานหาลูกค้าทันที (นับโควตา 1 ข้อความ)
  // ถ้า false ลูกค้ากดเมนู "ติดตามงาน" แล้วจะเห็นเลขที่งานเอง (ฟรี)
  pushOnAccept: true,
  acceptMessage: '📋 ร้านรับงานของคุณเข้าระบบแล้วครับ\nเลขที่งาน #{no} (จากใบแจ้งซ่อม #{req})\n{link}',
  // {link} = ลิงก์ใบงาน/ติดตามสถานะของ JoyFix (ถ้ามี) ไม่มี = ใช้ข้อความนี้แทน
  noLinkText: 'กดเมนู "ติดตามงาน" เพื่อดูสถานะได้ตลอดครับ',
  linkText: 'ดูใบงานและสถานะงานแบบเรียลไทม์:\n{url}',

  // คำขอที่ยังไม่มีใครรับ: เตือนพนักงานซ้ำ
  remindAfterMin: 15,      // เตือนครั้งแรกหลังลูกค้าแจ้ง (นาที)
  remindEveryMin: 60,      // เตือนซ้ำทุก (นาที)
  remindHours: [8, 20],    // เตือนเฉพาะช่วงเวลานี้ (8:00–20:00)

  // แจ้งเตือนพนักงานทาง LINE: หยุดส่งเมื่อโควตาเหลือน้อยกว่านี้ (เก็บไว้แจ้งลูกค้า)
  staffAlertReserve: 50,

  // ลูกค้า 1 คนมีคำขอที่รอรับงานได้ไม่เกิน (กันกดส่งซ้ำ/ก่อกวน)
  maxPendingPerUser: 3,
  // LINE ส่งมาแบบ standby (มีโมดูล/ระบบอื่นถือแชท) ตอบด้วย push แทน (ใช้โควตาข้อความ 1 ต่อครั้ง)
  pushInStandby: true,
};

// ปุ่มบนหน้าพนักงาน (ต้องมีบุ๊กมาร์กของพนักงาน)
const STAFF_ACTIONS = ['line_done', 'line_page', 'line_link', 'line_reqcancel', 'line_trackurl'];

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
  if (!reminderInstalled_()) {
    ScriptApp.newTrigger('lineRemind').timeBased().everyMinutes(10).create();
  }
  Logger.log('ตัวเตือนคำขอแจ้งซ่อมที่ยังไม่มีคนรับ: เปิดแล้ว (ทุก 10 นาที)');
  const to = PropertiesService.getScriptProperties().getProperty('alertEmail');
  Logger.log(to ? 'แจ้งเตือนงานใหม่ไปที่อีเมล: ' + to : 'ยังไม่ได้ตั้งอีเมลแจ้งเตือน: หน้าผู้ดูแล → ส่วนแจ้งเตือน');
}

function reminderInstalled_() {
  return ScriptApp.getProjectTriggers().some(t => t.getHandlerFunction() === 'lineRemind');
}

// ---------------------------------------------------------------------------
// การตั้งค่า (เก็บใน Script Properties ไม่อยู่ในโค้ด)
// ---------------------------------------------------------------------------

/**
 * token สำหรับเรียก LINE
 *   1. Channel access token (long-lived) ที่วางเอง
 *   2. ไม่มี: ขอ token ชั่วคราว (15 นาที) จาก Channel ID + ความลับแชนแนล
 *      (ดูได้ใน LINE OA Manager → ตั้งค่า → Messaging API ไม่ต้องเข้า LINE Developers)
 */
function lineToken_() {
  const props = PropertiesService.getScriptProperties();
  const longLived = props.getProperty('lineToken');
  if (longLived) return longLived;
  const id = props.getProperty('lineChannelId'), secret = props.getProperty('lineChannelSecret');
  if (!id || !secret) return '';
  const cache = CacheService.getScriptCache();
  const cached = cache.get('lineStatelessToken');
  if (cached) return cached;
  const res = UrlFetchApp.fetch('https://api.line.me/oauth2/v3/token', {
    method: 'post', muteHttpExceptions: true,
    payload: { grant_type: 'client_credentials', client_id: id, client_secret: secret },
  });
  let json = {};
  try { json = JSON.parse(res.getContentText() || '{}'); } catch (e) { json = {}; }
  if (res.getResponseCode() !== 200 || !json.access_token) return '';
  cache.put('lineStatelessToken', json.access_token, 780); // ใช้ได้ 15 นาที เก็บไว้ 13 นาที
  return json.access_token;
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
  const token = lineToken_();
  if (!token) return { code: 401, json: { message: 'ยังไม่ได้เชื่อม LINE' } };
  const opt = {
    method: method,
    headers: { Authorization: 'Bearer ' + token },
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
  'ค่าบริการ', 'ชำระแล้ว', 'สถานะ JoyFix', 'รับงานเมื่อ', 'เสร็จเมื่อ', 'แจ้ง LINE เมื่อ', 'อัปเดตล่าสุด', 'เบอร์โทร',
  'ลิงก์ใบงาน JoyFix'];
const LINK_COLS = ['LINE userId', 'ชื่อ LINE', 'เลขที่งาน', 'ผูกเมื่อ'];
const REQ_COLS = ['เลขคำขอ', 'LINE userId', 'ชื่อ LINE', 'ชื่อลูกค้า', 'เบอร์โทร', 'อุปกรณ์/ยี่ห้อ/รุ่น', 'อาการ',
  'รูปแบบบริการ', 'ที่อยู่', 'วันเวลาที่สะดวก', 'หมายเหตุ', 'สถานะ', 'เลขที่งาน JoyFix', 'แจ้งเมื่อ', 'รับงานเมื่อ',
  'เตือนพนักงานล่าสุด', 'SN', 'ยี่ห้อ', 'รุ่น'];
const REQ_KEYS = ['id', 'userId', 'lineName', 'name', 'phone', 'device', 'symptom', 'service', 'address', 'when', 'note',
  'status', 'jobNo', 'at', 'acceptedAt', 'remindedAt', 'sn', 'brand', 'model'];
const REQ_STATUS = { pending: 'รอร้านรับงาน', accepted: 'รับงานเข้าระบบแล้ว', cancelled: 'ยกเลิก' };

let DB_ = null;

function lineDb_() {
  if (DB_) return DB_;
  const props = PropertiesService.getScriptProperties();
  const id = props.getProperty('lineSheetId');
  let ss = null;
  if (id) { try { ss = SpreadsheetApp.openById(id); } catch (e) { ss = null; } }
  if (!ss) {
    ss = SpreadsheetApp.create('JoyFix LINE (ข้อมูลงานและลูกค้า)');
    ss.getSheets()[0].setName('งาน');
    props.setProperty('lineSheetId', ss.getId());
  }
  // ติดตั้งรุ่นก่อนแล้ว: เพิ่มแผ่นงาน/คอลัมน์ใหม่ให้เอง ข้อมูลเดิมอยู่ครบ
  ensureSheet_(ss, 'งาน', JOB_COLS);
  ensureSheet_(ss, 'ลูกค้า LINE', LINK_COLS);
  ensureSheet_(ss, 'คำขอ LINE', REQ_COLS);
  DB_ = ss;
  return ss;
}

function ensureSheet_(ss, name, cols) {
  const sh = ss.getSheetByName(name) || ss.insertSheet(name);
  const head = sh.getLastColumn() ? sh.getRange(1, 1, 1, sh.getLastColumn()).getDisplayValues()[0] : [];
  if (head.length < cols.length || head[0] !== cols[0]) {
    if (sh.getMaxColumns() < cols.length) sh.insertColumnsAfter(sh.getMaxColumns(), cols.length - sh.getMaxColumns());
    sh.getRange(1, 1, 1, cols.length).setValues([cols]);
    sh.setFrozenRows(1);
  }
  return sh;
}

/** เขียนทั้งแถวเป็นข้อความ (กัน Sheet ตัด 0 หน้าเบอร์/เลขงาน หรือแปลงวันที่เอง) */
function writeRow_(sh, row, values) {
  if (sh.getMaxColumns() < values.length) sh.insertColumnsAfter(sh.getMaxColumns(), values.length - sh.getMaxColumns());
  sh.getRange(row, 1, 1, values.length).setNumberFormat('@').setValues([values.map(v => v == null ? '' : String(v))]);
}

function sheetRows_(name) {
  const sh = lineDb_().getSheetByName(name);
  const values = sh.getDataRange().getDisplayValues();
  return { sheet: sh, rows: values.slice(1) };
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
    doneAt: r[10], notifiedAt: r[11], updatedAt: r[12], phone: r[13] || '', trackUrl: r[14] || '',
  };
}

function jobToRow_(j) {
  return [j.jobNo, j.customer || '', j.jobType || '', j.device || '', j.request || '', j.workNote || '',
    j.fee || '', j.paid ? 'ใช่' : '', j.status || '', j.receivedAt || '', j.doneAt || '', j.notifiedAt || '', now_(),
    j.phone || '', j.trackUrl || ''];
}

/** บันทึกงาน (อัปเดตถ้ามีอยู่แล้ว) คืนค่างานที่บันทึก */
function saveJob_(job, patch) {
  const lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    const found = findJob_(job.jobNo);
    const merged = Object.assign({}, found ? found.job : {}, stripEmpty_(job), patch || {});
    const sh = lineDb_().getSheetByName('งาน');
    writeRow_(sh, found ? found.row : sh.getLastRow() + 1, jobToRow_(merged));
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
  return code_(String(jobNo), 4);
}

/** รหัสสั้นจาก HMAC (ไม่มี I O 0 1 ที่อ่านสับสน) */
function code_(s, n) {
  const sig = Utilities.computeHmacSha256Signature(s, lineKey_());
  const abc = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  let out = '';
  for (let i = 0; i < n; i++) out += abc[(sig[i] + 256) % abc.length];
  return out;
}

function linkText_(jobNo) {
  return 'ใบงาน #' + jobNo + '-' + jobCode_(jobNo);
}

/** ลิงก์เปิดแชท LINE OA พร้อมพิมพ์ข้อความ "ใบงาน #เลข-รหัส" ไว้ให้ ลูกค้ากดส่งอย่างเดียว */
function linkUrl_(jobNo) {
  return oaUrl_(linkText_(jobNo));
}

/** ลิงก์เปิดแชท LINE OA พร้อมพิมพ์ข้อความไว้ให้ */
function oaUrl_(text) {
  const info = lineInfo_();
  if (!info) return '';
  return 'https://line.me/R/oaMessage/' + encodeURIComponent(info.basicId) + '/?' + encodeURIComponent(text);
}

// ---------------------------------------------------------------------------
// หน้าพนักงาน (มาจากบุ๊กมาร์ก "LINE ลูกค้า")
// ---------------------------------------------------------------------------

function lineStaffPage_(token, rawJob, msg, jobNo, reqHint) {
  if (!lineReady_()) {
    return page_('⚠️ ยังไม่ได้เชื่อม LINE OA', '<p>ให้ผู้ดูแลใส่ Channel access token ในหน้าจัดการพนักงานก่อน</p>');
  }
  const found = !rawJob.jobNo && jobNo ? findJob_(jobNo) : null;
  let job = rawJob.jobNo ? saveJob_(fromParsed_(rawJob)) : (found ? found.job : null);
  if (!job) return page_('⚠️ ไม่พบเลขที่งาน', '<p>เปิดหน้า <b>รายละเอียดงาน</b> แล้วกดบุ๊กมาร์กอีกครั้ง</p>');

  // งานที่เพิ่งเปิดจากคำขอ LINE: ผูกให้เองเมื่อเบอร์โทรตรงกัน
  const auto = rawJob.jobNo ? autoLinkReq_(job, reqHint, rawJob.pageText) : null;
  if (auto) {
    msg = (msg ? msg + '<br>' : '') + auto.msg;
    job = auto.job;
  }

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
    trackUrlSection_(token, job) +
    pendingSection_(token, job, reqHint) +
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

/**
 * ปุ่มบนหน้าพนักงาน: line_done (แจ้งงานเสร็จ) / line_page (กลับไปหน้า QR)
 * line_link (ผูกคำขอ LINE กับงาน) / line_reqcancel (ยกเลิกคำขอ)
 */
function lineStaffAction_(p) {
  if (!getUsers_()[p.token]) return page_('❌ บุ๊กมาร์กนี้ใช้ไม่ได้แล้ว', '<p>ขอลิงก์ตั้งค่าใหม่จากผู้ดูแลร้าน</p>');
  if (p.action === 'line_page') return lineStaffPage_(p.token, {}, '', p.jobNo);
  if (p.action === 'line_trackurl') {
    const found = findJob_(p.jobNo);
    const u = String(p.trackUrl || '').trim();
    if (!found) return page_('⚠️ ไม่พบงาน #' + esc_(p.jobNo), '');
    if (u && !/^https?:\/\/\S+$/.test(u)) return lineStaffPage_(p.token, {}, '❌ ลิงก์ไม่ถูกต้อง', p.jobNo);
    saveJob_(found.job, { trackUrl: u });
    return lineStaffPage_(p.token, {}, u ? '✅ บันทึกลิงก์ใบงาน JoyFix แล้ว' : 'ลบลิงก์แล้ว', p.jobNo);
  }
  if (p.action === 'line_link' || p.action === 'line_reqcancel') {
    const req = findReq_(p.reqId);
    let msg;
    if (!req || req.status !== REQ_STATUS.pending) msg = 'คำขอ #' + esc_(p.reqId) + ' ไม่ได้รอรับงานแล้ว';
    else if (p.action === 'line_reqcancel') {
      req.status = REQ_STATUS.cancelled;
      saveReq_(req);
      msg = '🗑️ ยกเลิกคำขอ #' + esc_(req.id) + ' แล้ว (ลูกค้ากดติดตามงานจะเห็นว่ายกเลิก)';
    } else {
      const found = findJob_(p.jobNo);
      msg = found ? linkReq_(req, found.job).msg : 'ไม่พบงาน #' + esc_(p.jobNo);
    }
    if (!p.jobNo) return syncPage_(p.token, { seen: 0, changed: [], msg: msg });
    return lineStaffPage_(p.token, {}, msg, p.jobNo);
  }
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
    status: j.status, receivedAt: j.receivedAt, phone: j.phone, trackUrl: j.trackUrl,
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
  const log = { at: now_(), events: (body.events || []).map(ev => ev.type + (ev.message ? ':' + ev.message.type : '') +
    (ev.source && ev.source.type !== 'user' ? ' (จาก' + (ev.source.type === 'group' ? 'กลุ่ม' : ev.source.type) + ' ระบบไม่ตอบ)' : '') +
    (ev.deliveryContext && ev.deliveryContext.isRedelivery ? ' (ส่งซ้ำ)' : '') +
    (ev.mode === 'standby' ? ' (โหมด standby ตอบไม่ได้)' : '') +
    (ev.type === 'message' && !ev.replyToken ? ' (ไม่มี replyToken)' : '')), errors: [] };
  LAST_REPLY_ = null;
  LAST_TEXT_ = '';
  (body.events || []).forEach(ev => {
    try { lineEvent_(ev); } catch (err) { console.error(err); log.errors.push(String(err && err.message || err)); }
  });
  log.reply = LAST_REPLY_;
  if (!LAST_REPLY_ && LAST_TEXT_) log.text = LAST_TEXT_;
  // เก็บไว้แสดงในหน้าผู้ดูแล (ใช้หาสาเหตุเวลาระบบไม่ตอบ) ไม่เก็บข้อความของลูกค้า
  try {
    const props = PropertiesService.getScriptProperties();
    let hist = [];
    try { hist = JSON.parse(props.getProperty('webhookHistory') || '[]'); } catch (e) { hist = []; }
    hist.unshift(log);
    props.setProperty('webhookHistory', JSON.stringify(hist.slice(0, 5)).slice(0, 8000));
    props.setProperty('lastWebhook', JSON.stringify(log).slice(0, 2000));
  } catch (e) {}
  return ContentService.createTextOutput('OK');
}

let LAST_REPLY_ = null;
let LAST_TEXT_ = '';

/** ส่วน "ข้อความจาก LINE ล่าสุด" ในหน้าผู้ดูแล */
function webhookStatus_() {
  const raw = PropertiesService.getScriptProperties().getProperty('lastWebhook');
  if (!raw) {
    return '<p style="background:#fff3cd;padding:8px">📭 <b>ยังไม่เคยได้รับข้อความจาก LINE</b><br>' +
      'ถ้าทักแชทแล้วยังขึ้นแบบนี้: ① ทำให้ใช้งานได้ → จัดการ → ✏️ → ผู้ที่มีสิทธิ์เข้าถึง ต้องเป็น <b>ทุกคน</b> → เวอร์ชันใหม่ ' +
      '② LINE OA Manager → ตั้งค่า → Messaging API → ลิงก์ Webhook ตรงกับช่องด้านล่าง → บันทึก ③ ตั้งค่าการตอบกลับ → Webhook เปิด</p>';
  }
  let l = {};
  try { l = JSON.parse(raw); } catch (e) { l = {}; }
  const r = l.reply;
  const ok = r && r.code === 200 && !(l.errors || []).length;
  return '<p style="background:' + (ok ? '#e8f8ee' : '#fdecea') + ';padding:8px">📨 ข้อความจาก LINE ล่าสุด: <b>' + esc_(l.at) +
    '</b> (' + esc_((l.events || []).join(', ') || 'ไม่มีข้อความ') + ')<br>' +
    (r ? 'ตอบกลับ: ' + (r.code === 200 ? '✅ สำเร็จ' + ((l.events || []).join().indexOf('standby') !== -1 ? ' (ส่งแบบ push ใช้โควตา 1 ข้อความ)' : '') : '❌ ' + esc_(r.code + ' ' + (r.message || ''))) : 'ระบบไม่ได้ตอบ (ข้อความที่ไม่ใช่คำสั่ง ให้พนักงานตอบเอง)' +
      (l.text ? '<br>ข้อความที่ได้รับ: <b>“' + esc_(l.text) + '”</b> ถ้านี่คือข้อความจากปุ่มเมนู ให้แก้ปุ่มในริชเมนูเป็นข้อความ <b>แจ้งซ่อม</b> หรือ <b>ติดตามงาน</b>' : '')) +
    ((l.errors || []).length ? '<br>❌ ผิดพลาด: ' + esc_(l.errors.join(' / ')) : '') + '</p>' +
    webhookHistory_();
}

function webhookHistory_() {
  let hist = [];
  try { hist = JSON.parse(PropertiesService.getScriptProperties().getProperty('webhookHistory') || '[]'); } catch (e) { hist = []; }
  if (hist.length < 2) return '<p style="font-size:13px">เวลาตอนนี้: ' + esc_(now_()) + '</p>';
  return '<details><summary>5 ครั้งล่าสุด (เวลาตอนนี้ ' + esc_(now_()) + ')</summary><ul style="font-size:13px">' +
    hist.map(l => '<li>' + esc_(l.at) + ' · ' + esc_((l.events || []).join(', ') || 'ไม่มีข้อความ') + ' · ' +
      (l.reply ? (l.reply.code === 200 ? '✅ ตอบแล้ว' : '❌ ' + esc_(l.reply.code)) : 'ไม่ได้ตอบ') +
      (l.text ? ' · “' + esc_(l.text) + '”' : '') + '</li>').join('') + '</ul></details>';
}

function lineEvent_(ev) {
  if (!ev.source || !ev.source.userId || ev.source.type !== 'user') return;
  // โหมด standby (มีระบบ/โมดูลอื่นถือแชทอยู่): LINE ไม่ให้ replyToken → ใช้ push แทน (นับโควตาข้อความ)
  PUSH_TO_ = '';
  if (!ev.replyToken) {
    if (ev.mode !== 'standby' || !LINE_CONFIG.pushInStandby || ev.type !== 'message') return;
    PUSH_TO_ = ev.source.userId;
  }
  const userId = ev.source.userId;
  // ลูกค้าเพิ่มเพื่อน: ทักทาย + ปุ่มแจ้งซ่อม
  if (ev.type === 'follow') {
    return lineReply_(ev.replyToken, [inviteFlex_(userId, null,
      'ยินดีต้อนรับครับ 🙏\nแจ้งซ่อมได้ทันทีโดยกดปุ่มด้านล่าง กรอกชื่อ เบอร์โทร และอาการ แล้วรับใบแจ้งซ่อมในแชทนี้เลยครับ')]);
  }
  if (ev.type !== 'message' || !ev.message || ev.message.type !== 'text') return;
  const text = String(ev.message.text).trim();

  const m = text.match(/ใบงาน\s*#?\s*(\d{3,7})\s*-\s*([A-Za-z0-9]{4})/);
  if (m) return lineReply_(ev.replyToken, claimJob_(userId, m[1], m[2].toUpperCase()));

  const r = text.match(/ใบแจ้งซ่อม\s*#?\s*(R\d+)\s*-\s*([A-Za-z0-9]{4})/i);
  if (r) return lineReply_(ev.replyToken, requestSheetReply_(userId, r[1].toUpperCase(), r[2].toUpperCase()));

  const s = text.match(/^พนักงาน\s*([A-Za-z0-9]{6})$/);
  if (s) return lineReply_(ev.replyToken, [textMsg_(registerStaff_(userId, s[1].toUpperCase()))]);

  const plain = text.replace(/\s+/g, '');
  if (isCommand_(text, LINE_CONFIG.trackKeywords)) {
    return lineReply_(ev.replyToken, trackMessages_(userId));
  }
  if (LINE_CONFIG.menuKeywords.some(k => plain.toLowerCase() === k)) {
    return lineReply_(ev.replyToken, [menuFlex_()]);
  }
  if (isCommand_(text, LINE_CONFIG.requestKeywords)) {
    return lineReply_(ev.replyToken, [inviteFlex_(userId, null,
      'กดปุ่มด้านล่างเพื่อกรอกรายละเอียดงานซ่อม ส่งแล้วได้ใบแจ้งซ่อมในแชทนี้ทันทีครับ')]);
  }
  // ลูกค้าพิมพ์ข้อมูลมาเอง (มีเบอร์โทร): ส่งปุ่มฟอร์มที่กรอกข้อมูลจากข้อความไว้ให้แล้ว ไม่ให้งานตกหล่น
  const phone = findPhone_(text);
  if (phone || findSn_(text)) {
    return lineReply_(ev.replyToken, [inviteFlex_(userId, { phone: phone, text: text },
      'ได้รับข้อมูลแล้วครับ 🙏 กดปุ่มด้านล่างเพื่อตรวจรายละเอียดแล้วกดส่ง ระบบจะเปิดงานซ่อมและส่งใบแจ้งซ่อมให้ทันทีครับ')]);
  }
  // ข้อความอื่น: ไม่ตอบ ให้พนักงานคุยเองในแชท (เก็บต้นข้อความไว้ให้ผู้ดูแลดูว่าปุ่มเมนูส่งอะไรมา)
  LAST_TEXT_ = text.slice(0, 40);
}

/**
 * ข้อความเป็นคำสั่งไหม: ไม่สนช่องว่าง อีโมจิ เครื่องหมาย
 * และรับข้อความสั้นที่มีคำสั่งอยู่ เช่น "🛠 แจ้งซ่อม", "แจ้งซ่อมครับ", "ติดตามงาน/สถานะ"
 */
function isCommand_(text, keywords) {
  // "เเ" (สระเอ 2 ตัว) พิมพ์แทน "แ" บ่อย
  const norm = s => String(s).toLowerCase().replace(/เเ/g, 'แ').replace(/[^\u0E00-\u0E7Fa-z0-9]/g, '');
  const t = norm(text);
  if (!t || t.length > 25) return false;
  return keywords.some(k => t.indexOf(norm(k)) !== -1);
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
  // คำขอที่ยังรอร้านรับงาน + ที่ยกเลิกภายใน 3 วัน (งานที่รับแล้วแสดงเป็นใบงานแทน)
  const reqs = reqsForUser_(userId).filter(r => r.status === REQ_STATUS.pending ||
    (r.status === REQ_STATUS.cancelled && ageMin_(r.at) < 3 * 24 * 60));
  const jobs = nos.map(n => (findJob_(n) || {}).job).filter(Boolean);
  const cards = reqs.map(reqFlex_).concat(jobs.map(jobFlex_)).slice(0, 10);
  if (!cards.length) {
    return [inviteFlex_(userId, null, 'ยังไม่มีงานที่ผูกกับ LINE นี้ครับ\nแจ้งซ่อมได้ทันทีที่ปุ่มด้านล่าง ' +
      'หรือสแกน QR บนใบรับงานจากร้านครับ')];
  }
  if (cards.length === 1) return cards;
  return [{
    type: 'flex', altText: 'สถานะงานของคุณ ' + cards.length + ' งาน',
    contents: { type: 'carousel', contents: cards.map(c => c.contents) },
  }];
}

let PUSH_TO_ = '';

function lineReply_(replyToken, messages) {
  let r;
  if (replyToken) {
    r = lineApi_('post', '/v2/bot/message/reply', { replyToken: replyToken, messages: messages.slice(0, 5) });
  } else if (PUSH_TO_) {
    const q = lineQuota_();
    r = q && q.remaining > 0
      ? lineApi_('post', '/v2/bot/message/push', { to: PUSH_TO_, messages: messages.slice(0, 5) })
      : { code: 429, json: { message: 'โควตาข้อความเดือนนี้หมดแล้ว (โหมด standby ต้องใช้โควตา)' } };
  } else {
    return;
  }
  LAST_REPLY_ = { code: r.code, message: r.code === 200 ? '' : String(r.json.message || '') +
    (r.json.details ? ' ' + JSON.stringify(r.json.details).slice(0, 300) : '') };
  if (r.code !== 200) console.error('LINE reply ' + r.code + ' ' + JSON.stringify(r.json));
}

function textMsg_(text) {
  return { type: 'text', text: text };
}

/** ใบงานแบบการ์ด (Flex Message) */
function jobFlex_(job) {
  if (job.trackUrl) return joyfixLinkFlex_(job);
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
          job.updatedAt ? { type: 'text', text: 'อัปเดตสถานะล่าสุด ' + job.updatedAt, size: 'xxs', color: '#AAAAAA',
            margin: 'md', wrap: true } : null,
        ].filter(Boolean),
      },
      footer: refreshFooter_(),
    },
  };
}

/** การ์ดงานที่มีลิงก์ของ JoyFix: ข้อมูลใบงานและสถานะให้ JoyFix แสดงเอง (เรียลไทม์) */
function joyfixLinkFlex_(job) {
  const done = !!job.doneAt;
  const shop = (lineInfo_() || {}).displayName || 'ร้าน';
  return {
    type: 'flex', altText: 'ใบงาน #' + job.jobNo + ' กดเพื่อดูสถานะงาน',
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
          done ? { type: 'text', text: '✅ ' + LINE_CONFIG.doneStatus, weight: 'bold', color: '#06C755', wrap: true } : null,
          { type: 'text', text: [job.jobType, job.device].filter(Boolean).join(' · ') || 'งานซ่อม', size: 'sm', wrap: true },
          { type: 'text', text: 'กดปุ่มด้านล่างเพื่อดูใบงานและสถานะล่าสุดจากระบบของร้าน', size: 'xs', color: '#888888', wrap: true },
        ].filter(Boolean),
      },
      footer: {
        type: 'box', layout: 'vertical', contents: [{
          type: 'button', style: 'primary', color: '#1A73E8',
          action: { type: 'uri', label: '📄 ดูใบงาน / สถานะงาน', uri: job.trackUrl },
        }],
      },
    },
  };
}

/** ส่วนลิงก์ใบงาน JoyFix บนหน้าพนักงาน */
function trackUrlSection_(token, job) {
  return '<form method="post" action="' + appUrl_() + '" target="_top" style="background:#f6f8fb;padding:8px;border-radius:8px">' +
    '<input type="hidden" name="token" value="' + esc_(token) + '"><input type="hidden" name="action" value="line_trackurl">' +
    '<input type="hidden" name="jobNo" value="' + esc_(job.jobNo) + '">' +
    '🔗 ลิงก์ใบงาน JoyFix ที่ส่งให้ลูกค้า: ' + (job.trackUrl ? '<a href="' + esc_(job.trackUrl) + '" target="_blank">เปิดดู</a> ✅'
      : '<b style="color:#a00">ไม่พบในหน้านี้</b>') +
    '<br><input name="trackUrl" value="' + esc_(job.trackUrl || '') + '" placeholder="วางลิงก์ติดตามงานจาก JoyFix" style="width:70%"> ' +
    '<button>บันทึก</button></form>';
}

/**
 * หาลิงก์ใบงาน/ติดตามสถานะของ JoyFix
 *   1. แม่แบบที่ผู้ดูแลตั้ง ({no} = เลขที่งาน)  2. ลิงก์ที่พนักงานวางเองไว้แล้ว
 *   3. ลิงก์ในหน้ารายละเอียดงาน (รวมลิงก์ใน QR) ที่มีเลขที่งาน หรือคำว่า track/status/ติดตาม
 */
function pickTrackUrl_(jobNo, linksJson, pageUrl) {
  const tpl = PropertiesService.getScriptProperties().getProperty('trackTpl');
  if (tpl) return tpl.replace(/\{no\}/g, encodeURIComponent(jobNo));
  const found = findJob_(jobNo);
  if (found && found.job.trackUrl) return found.job.trackUrl;
  let links = [];
  try { links = JSON.parse(linksJson || '[]'); } catch (e) { links = []; }
  const page = String(pageUrl || '').split('#')[0];
  let best = '', bestScore = 0;
  links.map(String).forEach(raw => {
    let u = raw.trim();
    // รูป QR (เช่น api.qrserver.com/?data=..., chart.googleapis.com/?chl=...): ใช้ลิงก์ที่อยู่ข้างใน
    const q = u.match(/[?&](?:data|chl|text|url)=([^&]+)/);
    if (/qr|chart\.googleapis/i.test(u) && q) { try { u = decodeURIComponent(q[1]); } catch (e) {} }
    if (!/^https?:\/\/[^\s"'<>]+$/i.test(u) || /script\.google|googleusercontent|line\.me/i.test(u) || u.split('#')[0] === page) return;
    let score = 0;
    if (new RegExp('(^|\\D)' + escapeRe_(jobNo) + '(\\D|$)').test(u)) score += 2;
    if (/track|status|follow|tracking|check|ติดตาม|สถานะ/i.test(decodeURI(u))) score += 2;
    if (/^https?:\/\/(www\.)?jfix\.me\/\w+/i.test(u)) score += 5; // ลิงก์ "ตรวจเช็คสถานะงานออนไลน์" ของ JoyFix
    if (/\.(png|jpe?g|gif|css|js)(\?|$)/i.test(u)) score -= 3;
    if (score > bestScore) { best = u; bestScore = score; }
  });
  return bestScore >= 2 ? best : '';
}

/** ปุ่ม "ดูสถานะล่าสุด" ใต้การ์ด = ส่งคำว่า ติดตามงาน (ระบบตอบกลับ ฟรี) */
function refreshFooter_() {
  return {
    type: 'box', layout: 'vertical', contents: [{
      type: 'button', style: 'link', height: 'sm',
      action: { type: 'message', label: '🔄 ดูสถานะล่าสุด', text: LINE_CONFIG.trackKeywords[0] },
    }],
  };
}

// ===========================================================================
// ลูกค้าแจ้งซ่อมเองทาง LINE
//   เมนู "แจ้งซ่อม" → ปุ่มเปิดฟอร์ม (ลิงก์มีรหัสผูก LINE ของลูกค้า) → ส่งฟอร์ม → ได้เลขคำขอ #R…
//   → ปุ่มส่งข้อความ "ใบแจ้งซ่อม #R…-รหัส" เข้าแชท → ระบบตอบกลับด้วยใบแจ้งซ่อม (ตอบกลับ = ฟรี)
//   พนักงานรับงานใน JoyFix แล้วกดบุ๊กมาร์กที่งานนั้น → ผูกคำขอกับเลขที่งาน → ลูกค้าเห็นใน "ติดตามงาน"
// ===========================================================================

// ---------------------------------------------------------------------------
// ข้อมูลคำขอ (แผ่นงาน "คำขอ LINE")
// ---------------------------------------------------------------------------

function allReqs_() {
  return sheetRows_('คำขอ LINE').rows.map((r, i) => {
    const o = { _row: i + 2 };
    REQ_KEYS.forEach((k, j) => { o[k] = r[j] || ''; });
    return o;
  }).filter(r => r.id);
}

function findReq_(id) {
  id = String(id || '').trim().toUpperCase();
  return allReqs_().filter(r => r.id === id)[0] || null;
}

function pendingReqs_() {
  return allReqs_().filter(r => r.status === REQ_STATUS.pending);
}

/** คำขอของลูกค้า LINE คนนี้ ล่าสุดก่อน */
function reqsForUser_(userId) {
  return allReqs_().filter(r => r.userId === userId).reverse();
}

/** บันทึกคำขอ (ใหม่ = ได้เลขคำขอ R1, R2, ...) */
function saveReq_(req) {
  const lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    const sh = lineDb_().getSheetByName('คำขอ LINE');
    if (!req.id) {
      const props = PropertiesService.getScriptProperties();
      const n = (parseInt(props.getProperty('reqSeq'), 10) || 0) + 1;
      props.setProperty('reqSeq', String(n));
      req.id = 'R' + n;
    }
    if (!req._row) req._row = sh.getLastRow() + 1;
    writeRow_(sh, req._row, REQ_KEYS.map(k => req[k] || ''));
    return req;
  } finally {
    lock.releaseLock();
  }
}

// ---------------------------------------------------------------------------
// ลิงก์ฟอร์ม: มี userId + ลายเซ็น (คนอื่นปลอมเป็นลูกค้าคนนี้ไม่ได้)
// ---------------------------------------------------------------------------

function formToken_(userId) {
  const sig = Utilities.base64EncodeWebSafe(Utilities.computeHmacSha256Signature('form:' + userId, lineKey_()));
  return userId + '.' + sig.replace(/=+$/, '').slice(0, 22);
}

function formUser_(token) {
  const t = String(token || '');
  const i = t.lastIndexOf('.');
  if (i < 1) return '';
  const userId = t.slice(0, i);
  return formToken_(userId) === t ? userId : '';
}

/** ลิงก์ฟอร์มแจ้งซ่อม ข้อความที่ลูกค้าพิมพ์มาเก็บไว้ใน cache (ลิงก์ LINE ยาวได้ไม่เกิน 1000 ตัวอักษร) */
function formUrl_(userId, prefill) {
  let url = appUrl_() + '?req=' + encodeURIComponent(formToken_(userId));
  if (prefill) {
    const key = Utilities.getUuid().replace(/-/g, '').slice(0, 12);
    CacheService.getScriptCache().put('pf_' + key, JSON.stringify(prefill).slice(0, 4000), 21600);
    url += '&pf=' + key;
  }
  return url;
}

/** เมนูในแชท (แทนริชเมนูบน iPad / คอมพิวเตอร์) */
function menuFlex_() {
  const b = (label, action, color) => ({ type: 'button', style: color ? 'primary' : 'secondary', color: color, height: 'sm',
    action: Object.assign({ label: label }, action) });
  const buttons = [
    b('🛠️ แจ้งซ่อม', { type: 'message', text: LINE_CONFIG.requestKeywords[0] }, '#06C755'),
    b('🔎 ติดตามงาน', { type: 'message', text: LINE_CONFIG.trackKeywords[0] }, '#1A73E8'),
    LINE_CONFIG.shopPhone ? b('📞 โทรหาร้าน', { type: 'uri', uri: 'tel:' + LINE_CONFIG.shopPhone }) : null,
    LINE_CONFIG.mapUrl ? b('📍 แผนที่ร้าน', { type: 'uri', uri: LINE_CONFIG.mapUrl }) : null,
  ].filter(Boolean);
  buttons.forEach(x => { if (!x.color) delete x.color; });
  return {
    type: 'flex', altText: 'เมนู: แจ้งซ่อม / ติดตามงาน',
    contents: {
      type: 'bubble',
      body: { type: 'box', layout: 'vertical', spacing: 'sm', contents: [
        { type: 'text', text: (lineInfo_() || {}).displayName || 'เมนู', weight: 'bold', size: 'lg' },
        { type: 'text', text: 'เลือกสิ่งที่ต้องการได้เลยครับ', size: 'sm', color: '#888888' },
      ].concat(buttons) },
    },
  };
}

/** การ์ดชวนแจ้งซ่อม + ปุ่มเปิดฟอร์ม */
function inviteFlex_(userId, prefill, intro) {
  return {
    type: 'flex', altText: 'แจ้งซ่อม: กดเพื่อกรอกรายละเอียดงาน',
    contents: {
      type: 'bubble',
      body: {
        type: 'box', layout: 'vertical', spacing: 'md', contents: [
          { type: 'text', text: '🛠️ แจ้งซ่อม', weight: 'bold', size: 'lg', color: '#1A73E8' },
          { type: 'text', text: intro, wrap: true, size: 'sm' },
        ],
      },
      footer: {
        type: 'box', layout: 'vertical', spacing: 'sm', contents: [
          { type: 'button', style: 'primary', color: '#06C755',
            action: { type: 'uri', label: 'กรอกแบบฟอร์มแจ้งซ่อม', uri: formUrl_(userId, prefill) } },
          { type: 'button', style: 'link', height: 'sm',
            action: { type: 'message', label: 'ดูสถานะงานของฉัน', text: LINE_CONFIG.trackKeywords[0] } },
        ],
      },
    },
  };
}

// ---------------------------------------------------------------------------
// หน้าฟอร์ม (ลูกค้าเปิดจากปุ่มใน LINE)
// ---------------------------------------------------------------------------

function requestFormPage_(p, error, values) {
  const userId = formUser_(p.req || p.u);
  if (!userId) return page_('❌ ลิงก์ไม่ถูกต้อง', '<p>กดเมนู "แจ้งซ่อม" ในแชท LINE ของร้านอีกครั้งครับ</p>');
  let v = values;
  if (!v) {
    // ค่าเริ่มต้น: ข้อมูลจากคำขอล่าสุดของลูกค้า + ข้อความที่พิมพ์มาในแชท
    const last = reqsForUser_(userId)[0] || {};
    v = { name: last.name || '', phone: last.phone || '', address: last.address || '' };
    const pf = p.pf ? CacheService.getScriptCache().get('pf_' + p.pf) : null;
    if (pf) {
      try {
        const o = JSON.parse(pf);
        if (o.phone) v.phone = o.phone;
        if (o.text) {
          v.sn = findSn_(o.text);
          const rest = String(o.text).replace(/(?:\+?66|0)[\d\s.\-]{8,12}\d/g, ' ').replace(SN_RE, ' ')
            .replace(/[ \t]+/g, ' ').trim();
          v.symptom = rest.slice(0, 500);
        }
      } catch (e) {}
    }
  }
  const services = LINE_CONFIG.services;
  const sv = v.service || services[0];
  const inp = (name, label, attrs) => '<label>' + label + '<input name="' + name + '" value="' + esc_(v[name] || '') + '" ' +
    (attrs || '') + '></label>';
  const html =
    '<style>label{display:block;margin:12px 0 0;font-weight:600}input,textarea,select{display:block;width:100%;' +
    'box-sizing:border-box;font-size:17px;padding:10px;margin-top:4px;border:1px solid #bbb;border-radius:8px;font-weight:400}' +
    '.req{color:#d00}.opt{color:#888;font-weight:400;font-size:13px}.radio{font-weight:400;display:flex;gap:8px;align-items:center}' +
    '.radio input{width:auto;display:inline}#go{width:100%;font-size:20px;padding:14px;margin-top:20px;background:#06c755;' +
    'color:#fff;border:0;border-radius:10px}</style>' +
    (error ? '<p style="background:#fee;color:#a00;padding:10px;border-radius:8px">' + esc_(error) + '</p>' : '') +
    '<form method="post" action="' + appUrl_() + '" target="_top" onsubmit="var b=document.getElementById(\'go\');' +
      'b.disabled=true;b.textContent=\'กำลังส่ง...\'">' +
    '<input type="hidden" name="action" value="req_submit">' +
    '<input type="hidden" name="u" value="' + esc_(formToken_(userId)) + '">' +
    '<input type="hidden" name="nonce" value="' + Utilities.getUuid() + '">' +
    inp('name', 'ชื่อ-นามสกุล <span class="req">*</span>', 'required maxlength="100" autocomplete="name"') +
    inp('phone', 'เบอร์โทร <span class="req">*</span>', 'required type="tel" inputmode="tel" maxlength="20" autocomplete="tel"') +
    inp('device', 'ประเภทเครื่อง <span class="opt">เช่น คอมพิวเตอร์ โน้ตบุ๊ก ปริ้นเตอร์</span>', 'maxlength="80"') +
    '<div style="display:flex;gap:10px"><div style="flex:1">' + inp('brand', 'ยี่ห้อ', 'maxlength="60"') + '</div>' +
      '<div style="flex:1">' + inp('model', 'รุ่น', 'maxlength="80"') + '</div></div>' +
    inp('sn', 'SN (Serial Number) ของเครื่อง <span class="opt">(ถ้ามี ดูที่สติกเกอร์ใต้/หลังเครื่อง)</span>',
      'maxlength="60" autocapitalize="characters" style="text-transform:uppercase"') +
    '<label>อาการ / สิ่งที่ต้องการให้ร้านทำ <span class="req">*</span><textarea name="symptom" rows="4" required ' +
      'maxlength="1000">' + esc_(v.symptom || '') + '</textarea></label>' +
    '<label>รูปแบบบริการ</label>' + services.map((s, i) =>
      '<label class="radio"><input type="radio" name="service" value="' + esc_(s) + '"' + (s === sv ? ' checked' : '') +
      ' onchange="sa()">' + esc_(s) + '</label>').join('') +
    '<div id="addr"><label>ที่อยู่ <span class="opt">(ถ้าให้ช่างไปหน้างาน/ไปรับเครื่อง)</span><textarea name="address" rows="2" ' +
      'maxlength="300">' + esc_(v.address || '') + '</textarea></label></div>' +
    inp('when', 'วัน/เวลาที่สะดวก <span class="opt">(ถ้ามี)</span>', 'maxlength="100"') +
    inp('note', 'หมายเหตุ <span class="opt">(ถ้ามี)</span>', 'maxlength="300"') +
    '<button id="go">ส่งแจ้งซ่อม</button></form>' +
    '<p style="color:#888;font-size:13px">ข้อมูลใช้สำหรับการซ่อมของร้านเท่านั้น</p>' +
    '<script>function sa(){var c=document.querySelector("input[name=service]:checked");' +
    'document.getElementById("addr").style.display=c&&c.value.indexOf("ไป")!==-1?"block":"none"}sa();</script>';
  return page_('🛠️ แจ้งซ่อม' + (lineInfo_() ? ' ' + esc_(lineInfo_().displayName) : ''), html);
}

function requestSubmit_(p) {
  const userId = formUser_(p.u);
  if (!userId) return page_('❌ ลิงก์ไม่ถูกต้อง', '<p>กดเมนู "แจ้งซ่อม" ในแชท LINE ของร้านอีกครั้งครับ</p>');
  const clip = (s, n) => String(s || '').replace(/\s+/g, ' ').trim().slice(0, n);
  const v = {
    name: clip(p.name, 100), phone: phoneDigits_(p.phone), device: clip(p.device, 150),
    sn: clip(p.sn, 60).toUpperCase(), brand: clip(p.brand, 60), model: clip(p.model, 80),
    symptom: String(p.symptom || '').trim().slice(0, 1000), service: clip(p.service, 60),
    address: clip(p.address, 300), when: clip(p.when, 100), note: clip(p.note, 300),
  };
  if (LINE_CONFIG.services.indexOf(v.service) === -1) v.service = LINE_CONFIG.services[0];
  if (!v.name) return requestFormPage_(p, 'กรุณากรอกชื่อ', v);
  if (!/^0\d{8,9}$/.test(v.phone)) return requestFormPage_(p, 'เบอร์โทรไม่ถูกต้อง (ตัวเลข 9–10 หลัก ขึ้นต้นด้วย 0)', v);
  if (!v.symptom) return requestFormPage_(p, 'กรุณากรอกอาการ', v);

  // กดส่งซ้ำ (เน็ตช้า/กดย้อนกลับ): ใช้คำขอเดิม
  const cache = CacheService.getScriptCache();
  const dupId = p.nonce ? cache.get('nonce_' + p.nonce) : null;
  const mine = reqsForUser_(userId);
  const pend = mine.filter(r => r.status === REQ_STATUS.pending);
  const same = (dupId && findReq_(dupId)) ||
    pend.filter(r => r.phone === v.phone && r.symptom === v.symptom)[0];
  if (same) return requestDonePage_(same, true);
  if (pend.length >= LINE_CONFIG.maxPendingPerUser) {
    return page_('⚠️ มีคำขอที่รอร้านรับงานอยู่แล้ว ' + pend.length + ' รายการ',
      '<p>ร้านจะติดต่อกลับโดยเร็วครับ ถ้าต้องการแจ้งเพิ่ม กรุณาทักแชทหรือโทรหาร้าน</p>' +
      pend.map(r => '<p>#' + esc_(r.id) + ' ' + esc_(r.device || '') + ' ' + esc_(r.symptom.slice(0, 60)) + '</p>').join(''));
  }

  let lineName = '';
  const prof = lineApi_('get', '/v2/bot/profile/' + encodeURIComponent(userId));
  if (prof.code === 200) lineName = prof.json.displayName || '';
  const req = saveReq_(Object.assign(v, {
    userId: userId, lineName: lineName, status: REQ_STATUS.pending, at: now_(),
  }));
  if (p.nonce) cache.put('nonce_' + p.nonce, req.id, 3600);
  try { alertStaff_(req, false); } catch (e) { console.error(e); }
  return requestDonePage_(req, false);
}

function reqText_(req) {
  return 'ใบแจ้งซ่อม #' + req.id + '-' + code_('req:' + req.id, 4);
}

function requestDonePage_(req, again) {
  const url = oaUrl_(reqText_(req));
  return page_('✅ ส่งแจ้งซ่อมแล้ว',
    (again ? '<p style="color:#666">(ส่งไปแล้วก่อนหน้านี้ ไม่ได้สร้างซ้ำ)</p>' : '') +
    '<p style="font-size:22px;margin:0">เลขคำขอ <b>#' + esc_(req.id) + '</b></p>' +
    '<p>' + esc_(req.name) + ' · ' + esc_(fmtPhone_(req.phone)) + '<br>' + esc_(req.device || '') + ' ' +
      esc_(req.symptom.slice(0, 120)) + '</p>' +
    (url ? '<a href="' + esc_(url) + '" target="_top" style="display:block;text-align:center;font-size:20px;padding:16px;' +
      'background:#06c755;color:#fff;border-radius:10px;text-decoration:none;margin:16px 0">📩 รับใบแจ้งซ่อมในแชท LINE</a>' +
      '<p style="text-align:center;color:#666">กดปุ่มแล้วกด <b>ส่ง</b> ในแชท</p>' : '') +
    '<p>ร้านได้รับเรื่องแล้ว เมื่อพนักงานรับงานเข้าระบบ คุณจะได้เลขที่งาน ดูสถานะได้ตลอดที่เมนู <b>"ติดตามงาน"</b></p>');
}

/** ลูกค้าส่ง "ใบแจ้งซ่อม #R…-รหัส" เข้าแชท */
function requestSheetReply_(userId, id, code) {
  const req = findReq_(id);
  if (!req || code !== code_('req:' + id, 4)) return [textMsg_('ไม่พบใบแจ้งซ่อมนี้ครับ กดเมนู "แจ้งซ่อม" เพื่อแจ้งใหม่ได้เลยครับ')];
  if (req.userId !== userId) return [textMsg_('ใบแจ้งซ่อมนี้เป็นของ LINE บัญชีอื่นครับ')];
  if (req.status === REQ_STATUS.accepted && req.jobNo) {
    const found = findJob_(req.jobNo);
    if (found) return [found.job && jobFlex_(found.job)];
  }
  return [reqFlex_(req),
    textMsg_('ร้านได้รับเรื่องแล้วครับ 🙏 พนักงานจะรับงานเข้าระบบและติดต่อกลับโดยเร็ว\nดูสถานะได้ตลอดที่เมนู "ติดตามงาน"')];
}

/** ใบแจ้งซ่อม (ยังไม่มีเลขที่งาน JoyFix) */
function reqFlex_(req) {
  const cancelled = req.status === REQ_STATUS.cancelled;
  const row = (k, v) => v ? {
    type: 'box', layout: 'baseline', spacing: 'sm', contents: [
      { type: 'text', text: k, size: 'sm', color: '#888888', flex: 3 },
      { type: 'text', text: String(v).slice(0, 300), size: 'sm', wrap: true, flex: 7 },
    ],
  } : null;
  const shop = (lineInfo_() || {}).displayName || 'ร้าน';
  const color = cancelled ? '#888888' : '#F29900';
  const status = cancelled ? 'ยกเลิกแล้ว (สอบถามร้านได้ในแชท)' : REQ_STATUS.pending;
  return {
    type: 'flex', altText: 'ใบแจ้งซ่อม #' + req.id + ' สถานะ: ' + status,
    contents: {
      type: 'bubble',
      header: {
        type: 'box', layout: 'vertical', backgroundColor: color, contents: [
          { type: 'text', text: shop, size: 'xs', color: '#FFFFFF' },
          { type: 'text', text: 'ใบแจ้งซ่อม #' + req.id, size: 'xl', weight: 'bold', color: '#FFFFFF' },
        ],
      },
      body: {
        type: 'box', layout: 'vertical', spacing: 'sm', contents: [
          { type: 'text', text: (cancelled ? '✖ ' : '⏳ ') + status, weight: 'bold', wrap: true, color: color },
          { type: 'separator', margin: 'md' },
          row('ลูกค้า', req.name),
          row('เบอร์โทร', fmtPhone_(req.phone)),
          row('อุปกรณ์', [req.device, req.brand, req.model].filter(Boolean).join(' ')),
          row('SN', req.sn),
          row('อาการ', req.symptom),
          row('บริการ', req.service),
          row('ที่อยู่', req.address),
          row('สะดวก', req.when),
          row('แจ้งเมื่อ', req.at),
          cancelled ? null : { type: 'text', text: 'เมื่อร้านรับงานเข้าระบบ จะได้เลขที่งานในการ์ดนี้', size: 'xxs',
            color: '#AAAAAA', margin: 'md', wrap: true },
        ].filter(Boolean),
      },
      footer: refreshFooter_(),
    },
  };
}

// ---------------------------------------------------------------------------
// พนักงาน: ผูก LINE ไว้รับแจ้งเตือน / แจ้งเตือนงานใหม่ / เตือนซ้ำ
// ---------------------------------------------------------------------------

function staffCode_(token) {
  return code_('staff:' + token, 6);
}

function registerStaff_(userId, code) {
  const users = getUsers_();
  const t = Object.keys(users).filter(k => staffCode_(k) === code)[0];
  if (!t) return 'รหัสพนักงานไม่ถูกต้องครับ ดูรหัสจากหน้าผู้ดูแล';
  users[t].lineUserId = userId;
  saveUsers_(users);
  return '✅ ผูก LINE นี้กับพนักงาน ' + users[t].name + ' แล้ว\nจะได้แจ้งเตือนเมื่อลูกค้าแจ้งซ่อม (ถ้าผู้ดูแลเปิดแจ้งเตือนทาง LINE)';
}

function reqSummary_(req) {
  const dev = [req.device, req.brand, req.model].filter(Boolean).join(' ');
  return ['ชื่อ: ' + req.name, 'เบอร์: ' + fmtPhone_(req.phone), dev ? 'อุปกรณ์: ' + dev : '',
    req.sn ? 'SN: ' + req.sn : '',
    'อาการ: ' + req.symptom, 'บริการ: ' + req.service, req.address ? 'ที่อยู่: ' + req.address : '',
    req.when ? 'สะดวก: ' + req.when : '', req.note ? 'หมายเหตุ: ' + req.note : '', 'แจ้งเมื่อ: ' + req.at]
    .filter(Boolean).join('\n');
}

/** แจ้งพนักงาน: อีเมล (ฟรี) + LINE พนักงานที่ผูกไว้ (นับโควตา, ถ้าเปิดไว้) */
function alertStaff_(req, remind) {
  const props = PropertiesService.getScriptProperties();
  const head = (remind ? '⏰ ยังไม่มีคนรับงาน' : '🔔 แจ้งซ่อมใหม่จาก LINE') + ' #' + req.id;
  const text = head + '\n' + reqSummary_(req) + '\n\nรับงาน: เปิด JoyFix หน้าเปิดงานใหม่ → กดบุ๊กมาร์ก "LINE ลูกค้า" → เลือก #' +
    req.id + ' → บันทึก → เปิดงานนั้นแล้วกดบุ๊กมาร์กอีกครั้ง';
  const sent = [];
  const to = props.getProperty('alertEmail');
  if (to) {
    try {
      MailApp.sendEmail(to, head + ' ' + req.name + ' ' + (req.device || ''), text + '\n\nเปิด Sheet: ' + lineDb_().getUrl());
      sent.push('email');
    } catch (e) { console.error(e); }
  }
  if (props.getProperty('alertLine')) {
    const users = getUsers_();
    const ids = Object.keys(users).map(k => users[k].lineUserId).filter(Boolean)
      .filter((v, i, a) => a.indexOf(v) === i).slice(0, 500);
    const quota = ids.length ? lineQuota_() : null;
    if (quota && quota.remaining - ids.length >= LINE_CONFIG.staffAlertReserve) {
      const r = lineApi_('post', '/v2/bot/message/multicast', { to: ids, messages: [textMsg_(text)] });
      if (r.code === 200) sent.push('line');
    }
  }
  return sent;
}

/** ตัวเตือน (ตั้งให้รันทุก 10 นาทีด้วย lineSetup): คำขอที่ยังไม่มีคนรับ */
function lineRemind() {
  const h = parseInt(Utilities.formatDate(new Date(), Session.getScriptTimeZone(), 'H'), 10);
  if (h < LINE_CONFIG.remindHours[0] || h >= LINE_CONFIG.remindHours[1]) return;
  pendingReqs_().forEach(req => {
    if (ageMin_(req.at) < LINE_CONFIG.remindAfterMin) return;
    if (req.remindedAt && ageMin_(req.remindedAt) < LINE_CONFIG.remindEveryMin) return;
    alertStaff_(req, true);
    req.remindedAt = now_();
    saveReq_(req);
  });
}

// ---------------------------------------------------------------------------
// ผูกคำขอกับงานใน JoyFix
// ---------------------------------------------------------------------------

function samePhone_(a, b) {
  a = phoneDigits_(a); b = phoneDigits_(b);
  return a.length >= 9 && b.length >= 9 && a.slice(-9) === b.slice(-9);
}

/**
 * พนักงานกดบุ๊กมาร์กที่งาน: ผูกให้เองเมื่อเบอร์โทรในงานตรงกับคำขอที่รอรับงาน
 * (คำขอที่เพิ่งกรอกลงฟอร์ม = reqHint ได้ก่อน) ไม่ตรง = ให้พนักงานกดผูกเองในหน้า
 */
function autoLinkReq_(job, reqHint, pageText) {
  const phones = allPhones_(pageText).concat(job.phone ? [job.phone] : []);
  if (!phones.length) return null;
  const all = allReqs_();
  if (all.some(r => r.jobNo === job.jobNo)) return null;
  const cands = all.filter(r => r.status === REQ_STATUS.pending && phones.some(p => samePhone_(r.phone, p)));
  const req = cands.filter(r => r.id === String(reqHint || '').toUpperCase())[0] || (cands.length === 1 ? cands[0] : null);
  return req ? linkReq_(req, job) : null;
}

/** ข้อความรับงาน: มีลิงก์ใบงาน JoyFix = ส่งลิงก์ของ JoyFix / ไม่มี = ใบงานของระบบ */
function acceptMessages_(job, req) {
  const link = job.trackUrl ? LINE_CONFIG.linkText.replace('{url}', job.trackUrl) : LINE_CONFIG.noLinkText;
  const text = LINE_CONFIG.acceptMessage.replace('{no}', job.jobNo).replace('{req}', req.id).replace('{link}', link);
  return [textMsg_(text), jobFlex_(job)];
}

function linkReq_(req, job) {
  req.status = REQ_STATUS.accepted;
  req.jobNo = job.jobNo;
  req.acceptedAt = now_();
  saveReq_(req);
  addLink_(req.userId, req.lineName, job.jobNo);
  const patch = {};
  patch.phone = req.phone; // เบอร์ลูกค้า (ใบงานมีเบอร์ร้านปนอยู่)
  if (!job.customer) patch.customer = req.name;
  if (!job.request) patch.request = req.symptom;
  if (!job.device) patch.device = [req.device, req.brand, req.model].filter(Boolean).join(' ');
  if (!job.receivedAt) patch.receivedAt = req.acceptedAt;
  job = saveJob_(job, patch);

  let msg = '📎 ผูกงาน #' + esc_(job.jobNo) + ' กับใบแจ้งซ่อม LINE #' + esc_(req.id) + ' (' + esc_(req.name) + ') แล้ว';
  if (LINE_CONFIG.pushOnAccept) {
    const quota = lineQuota_();
    if (quota && quota.remaining >= 1) {
      const r = lineApi_('post', '/v2/bot/message/push', { to: req.userId, messages: acceptMessages_(job, req) });
      msg += r.code === 200 ? ' — ส่งเลขที่งาน' + (job.trackUrl ? ' + ลิงก์ใบงาน JoyFix' : '') + 'ให้ลูกค้าทาง LINE แล้ว ✅' +
        (job.trackUrl ? '' : '<br>⚠️ ไม่พบลิงก์ใบงานของ JoyFix ในหน้านี้ ลูกค้าได้ใบงานของระบบแทน (ตั้งลิงก์ได้ด้านล่าง)')
        : ' — ส่ง LINE ไม่สำเร็จ (' + r.code + ') ลูกค้ากด "ติดตามงาน" ยังเห็นเลขที่งาน';
    } else {
      msg += ' — โควตาข้อความเดือนนี้หมด ไม่ได้ส่ง ลูกค้ากด "ติดตามงาน" จะเห็นเลขที่งานเอง (ฟรี)';
    }
  } else {
    msg += ' — ลูกค้ากด "ติดตามงาน" จะเห็นเลขที่งาน';
  }
  return { msg: msg, job: job };
}

/** ส่วน "คำขอจาก LINE ที่รอรับงาน" บนหน้าพนักงาน */
function pendingSection_(token, job, reqHint) {
  const all = allReqs_();
  const linked = job ? all.filter(r => r.jobNo === job.jobNo) : [];
  const hintId = String(reqHint || '').toUpperCase();
  const score = r => (job && samePhone_(r.phone, job.phone) ? 2 : 0) + (r.id === hintId ? 1 : 0);
  const pend = all.filter(r => r.status === REQ_STATUS.pending).sort((a, b) => score(b) - score(a));
  const form = (action, reqId, label, extra) =>
    '<form method="post" action="' + appUrl_() + '" target="_top" style="display:inline">' +
    '<input type="hidden" name="token" value="' + esc_(token) + '"><input type="hidden" name="action" value="' + action + '">' +
    '<input type="hidden" name="reqId" value="' + esc_(reqId) + '">' +
    (job ? '<input type="hidden" name="jobNo" value="' + esc_(job.jobNo) + '">' : '') +
    '<button ' + (extra || '') + '>' + label + '</button></form> ';
  let html = linked.length ? '<p>📎 งานนี้มาจากใบแจ้งซ่อม LINE ' + linked.map(r => '#' + esc_(r.id)).join(', ') + '</p>' : '';
  if (!pend.length) return html;
  html += '<h3>📥 คำขอแจ้งซ่อมจาก LINE ที่รอรับงาน (' + pend.length + ')</h3>';
  pend.slice(0, 20).forEach(r => {
    const s = score(r);
    html += '<div style="border:1px solid ' + (s ? '#06c755' : '#ccc') + ';border-radius:8px;padding:8px;margin:8px 0">' +
      (s >= 2 ? '<b style="color:#06c755">เบอร์โทรตรงกับงานนี้</b><br>' : (s ? '<b style="color:#06c755">เพิ่งกรอกลงฟอร์ม</b><br>' : '')) +
      '<b>#' + esc_(r.id) + '</b> <span style="white-space:pre-wrap">' + esc_(reqSummary_(r)) + '</span><br>' +
      '<textarea readonly style="position:absolute;left:-9999px">' + esc_(reqSummary_(r)) + '</textarea>' +
      '<button onclick="copy(this.previousElementSibling)">คัดลอกข้อมูล</button> ' +
      (job && !linked.length ? form('line_link', r.id, '📎 ผูกกับงาน #' + esc_(job.jobNo),
        'style="background:#06c755;color:#fff;border:0;border-radius:6px"') : '') +
      form('line_reqcancel', r.id, 'ยกเลิกคำขอ', 'onclick="return confirm(\'ยกเลิกคำขอ #' + esc_(r.id) + '?\')"') +
      '</div>';
  });
  return html + (job && !linked.length ? '<p style="color:#666">ผูกแล้ว ลูกค้าจะได้เลขที่งาน #' + esc_(job.jobNo) +
    ' และดูสถานะได้ใน LINE ทันที</p>' : '');
}

// ---------------------------------------------------------------------------
// อัปเดตสถานะทีละหลายงานจากตารางหน้ารายการงาน JoyFix
// ---------------------------------------------------------------------------

function syncGrid_(grids) {
  const lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    const sh = lineDb_().getSheetByName('งาน');
    const values = sh.getDataRange().getDisplayValues();
    const index = {};
    for (let i = 1; i < values.length; i++) if (values[i][0]) index[values[i][0]] = i;
    const seen = {}, changed = [];
    (Array.isArray(grids) ? grids : []).forEach(g => {
      const h = (g.h || []).map(String);
      const si = pickCol_(h, [/^สถานะการทำงาน/, /^สถานะ(?!ประกัน)/]);
      if (si < 0) return;
      const ni = pickCol_(h, [/^เลขที่งาน/, /^หมายเลขงาน/, /^เลขที่/, /^(No\.?|#)$/i]);
      (g.r || []).forEach(r => {
        let no = ni >= 0 ? r[ni] : (r.filter(c => /^\d{3,7}$/.test(String(c).trim()))[0] || '');
        no = String(no || '').replace(/^#/, '').trim();
        if (!(no in index) || seen[no]) return;
        seen[no] = true;
        const st = String(r[si] || '').trim();
        const row = values[index[no]];
        if (st && row[8] !== st) {
          row[8] = st;
          row[12] = now_();
          changed.push({ no: no, status: st, row: index[no] + 1, values: row });
        }
      });
    });
    changed.forEach(c => {
      const v = c.values.slice(0, JOB_COLS.length);
      while (v.length < JOB_COLS.length) v.push('');
      writeRow_(sh, c.row, v);
    });
    return { seen: Object.keys(seen).length, changed: changed };
  } finally {
    lock.releaseLock();
  }
}

function pickCol_(headers, patterns) {
  for (const re of patterns) {
    const i = headers.findIndex(h => re.test(h.trim()));
    if (i >= 0) return i;
  }
  return -1;
}

function syncPage_(token, r) {
  return page_('🔄 อัปเดตสถานะงานให้ลูกค้า',
    (r.msg ? '<p style="background:#eef;padding:8px">' + r.msg + '</p>' : '') +
    (r.seen || r.changed.length ? '<p>งานในตารางที่ลูกค้าติดตามใน LINE: <b>' + r.seen + '</b> งาน · สถานะเปลี่ยน <b>' +
      r.changed.length + '</b> งาน</p>' +
      (r.changed.length ? '<ul>' + r.changed.map(c => '<li>#' + esc_(c.no) + ': ' + esc_(c.status) + '</li>').join('') + '</ul>' : '') +
      '<p style="color:#666">ลูกค้ากด "ติดตามงาน" ใน LINE จะเห็นสถานะนี้ทันที (งานที่ยังไม่เคยกดบุ๊กมาร์ก ระบบยังไม่รู้จัก)</p>'
      : '<p>ไม่พบงานที่ลูกค้าติดตามใน LINE ในตารางหน้านี้</p>') +
    pendingSection_(token, null) + copyScript_());
}

// ---------------------------------------------------------------------------
// รายการคำขอสำหรับบุ๊กมาร์ก (JSONP: หน้า JoyFix โหลดเป็น <script>)
// ---------------------------------------------------------------------------

function pendingJsonp_(p) {
  const cb = String(p.cb || '');
  if (!/^[A-Za-z_$][\w$]{0,40}$/.test(cb)) return ContentService.createTextOutput('');
  let data = { items: [] };
  if (!getUsers_()[p.pending]) data = { error: 'token' };
  else if (p.reqId) {
    const r = findReq_(p.reqId);
    const j = r && r.jobNo ? (findJob_(r.jobNo) || {}).job : null;
    data = { req: r ? { id: r.id, status: r.status, jobNo: r.jobNo, linked: r.status === REQ_STATUS.accepted,
      trackUrl: j ? j.trackUrl : '' } : null };
  } else {
    data.items = pendingReqs_().slice(0, 20).map(r => ({
      id: r.id, name: r.name, first: splitName_(r.name)[0], last: splitName_(r.name)[1], phone: r.phone,
      address: r.address, device: r.device, brand: r.brand, model: r.model, sn: r.sn, symptom: r.symptom,
      service: r.service, at: r.at,
      extra: ['แจ้งซ่อมทาง LINE #' + r.id, r.service, r.when ? 'สะดวก ' + r.when : '', r.note].filter(Boolean).join(' / '),
    }));
  }
  return ContentService.createTextOutput(cb + '(' + JSON.stringify(data) + ');')
    .setMimeType(ContentService.MimeType.JAVASCRIPT);
}

// ---------------------------------------------------------------------------
// เบอร์โทร / เวลา
// ---------------------------------------------------------------------------

/** เบอร์ไทยเป็นตัวเลขล้วน (+66 → 0) */
function phoneDigits_(s) {
  let d = String(s || '').replace(/[^\d+]/g, '');
  if (/^\+?66/.test(d)) d = '0' + d.replace(/^\+?66/, '');
  return d.replace(/\D/g, '');
}

// SN: ABC123 / S/N ABC123 / Serial No. ABC123 / เลขเครื่อง ABC123
const SN_RE = /(?:\bS\s*\/?\s*N|Serial(?:\s*(?:No\.?|Number))?|เลขเครื่อง|หมายเลขเครื่อง)\s*[:：.#]?\s*([A-Za-z0-9][A-Za-z0-9\-\/]{3,39})/i;

function findSn_(text) {
  const m = String(text || '').match(SN_RE);
  return m ? m[1].toUpperCase() : '';
}

/** "สมชาย ใจดี" → ["สมชาย", "ใจดี"] (ชื่อหน่วยงานไม่มีช่องว่าง = ชื่ออย่างเดียว) */
function splitName_(s) {
  const t = String(s || '').trim().replace(/^(นาย|นางสาว|นาง|น\.ส\.|คุณ)\s*/, '');
  const i = t.indexOf(' ');
  return i < 0 ? [t, ''] : [t.slice(0, i), t.slice(i + 1).trim()];
}

/** ทุกเบอร์ในข้อความ */
function allPhones_(text) {
  return (String(text || '').match(/(?:\+?66|0)[\d\s.\-]{7,13}\d/g) || []).map(phoneDigits_)
    .filter(d => /^0\d{8,9}$/.test(d));
}

function findPhone_(text) {
  const m = String(text).match(/(?:\+?66|0)[\d\s.\-]{8,12}\d/g) || [];
  for (const s of m) {
    const d = phoneDigits_(s);
    if (/^0\d{8,9}$/.test(d)) return d;
  }
  return '';
}

function fmtPhone_(d) {
  d = phoneDigits_(d);
  if (d.length === 10) return d.slice(0, 3) + '-' + d.slice(3, 6) + '-' + d.slice(6);
  if (d.length === 9) return d.slice(0, 2) + '-' + d.slice(2, 5) + '-' + d.slice(5);
  return d;
}

/** อายุ (นาที) ของเวลาที่เก็บด้วย now_() เช่น 16/12/2026 14:05 */
function ageMin_(s) {
  const m = String(s || '').match(/^(\d{1,2})\/(\d{1,2})\/(\d{4}) (\d{1,2}):(\d{2})/);
  if (!m) return Infinity;
  const tz = Session.getScriptTimeZone();
  const nowParts = Utilities.formatDate(new Date(), tz, 'yyyy,M,d,H,m').split(',').map(Number);
  const nowMin = Date.UTC(nowParts[0], nowParts[1] - 1, nowParts[2], nowParts[3], nowParts[4]) / 60000;
  const thenMin = Date.UTC(+m[3], +m[2] - 1, +m[1], +m[4], +m[5]) / 60000;
  return nowMin - thenMin;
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

function fmtMoney_(n) {
  return n % 1 === 0 ? String(n) : n.toFixed(2);
}

function esc_(s) {
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function escapeRe_(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}
