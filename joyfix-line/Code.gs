/**
 * JoyFix → LINE OA (โปรเจกต์แยก ไม่เกี่ยวกับ JoyFix → ปฏิทิน)
 * ออกแบบให้ใช้แพ็กเกจฟรีของ LINE ได้ ไม่มีค่าใช้จ่าย
 *
 *   1. ส่งใบงาน: พนักงานกดบุ๊กมาร์ก "LINE ลูกค้า" ที่งานใน JoyFix → ได้ QR ให้ลูกค้าสแกน → ลูกค้ากดส่ง
 *      ระบบตอบกลับด้วยใบงาน (ข้อความตอบกลับ = ฟรี ไม่นับโควตา)
 *   2. แจ้งงานเสร็จ: หน้าเดียวกัน กด "แจ้งลูกค้าว่างานเสร็จ" → ส่งข้อความหาลูกค้า (นับโควตา 1 ข้อความต่อคน)
 *   3. ติดตามงาน: ลูกค้ากดเมนู "ติดตามงาน" ใน LINE → ระบบตอบสถานะ (ข้อความตอบกลับ = ฟรี)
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
  const users = getUsers_();
  if (p.setup && users[p.setup]) return setupPage_(p.setup, users[p.setup]);
  if (p.admin && p.admin === adminKey_()) return adminPage_('');
  return page_('JoyFix → LINE', '<p>ระบบพร้อมใช้งาน ขอลิงก์ตั้งค่าของคุณจากผู้ดูแลร้าน</p>');
}

function doPost(e) {
  const p = (e && e.parameter) || {};
  if (p.line) return p.line === lineKey_() ? lineWebhook_(e) : ContentService.createTextOutput('OK');
  if (p.action === 'line_done' || p.action === 'line_page') return lineStaffAction_(p);
  if (p.action) return adminAction_(p);

  // จากบุ๊กมาร์ก "LINE ลูกค้า"
  if (!getUsers_()[p.token]) {
    return page_('❌ บุ๊กมาร์กนี้ใช้ไม่ได้แล้ว', '<p>ขอลิงก์ตั้งค่าใหม่จากผู้ดูแลร้าน</p>');
  }
  const job = parseJobText(p.text || '');
  if (!job.jobNo) {
    return page_('⚠️ ไม่พบเลขที่งาน', '<p>เปิดหน้า <b>รายละเอียดงาน</b> ที่มีเลขที่งานก่อน แล้วกดบุ๊กมาร์กอีกครั้ง</p>' +
      debug_(p.text, true));
  }
  return lineStaffPage_(p.token, job, '');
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
      '<td>' + form('remove', '<input type="hidden" name="token" value="' + t + '">', 'ลบ',
        'onsubmit="return confirm(\'ลบ ' + esc_(u.name) + '?\')"') + '</td></tr>';
  }).join('');

  return page_('⚙️ JoyFix → LINE: ผู้ดูแล',
    (msg ? '<p style="background:#eef;padding:8px">' + esc_(msg) + '</p>' : '') +
    lineAdminSection_(form) +
    '<h3>👥 พนักงาน</h3>' +
    '<table border="1" cellpadding="6" style="border-collapse:collapse;width:100%">' +
    '<tr><th>ชื่อ</th><th>ลิงก์ตั้งค่า (ส่งให้พนักงาน)</th><th></th></tr>' +
    (rows || '<tr><td colspan="3">ยังไม่มีพนักงาน</td></tr>') + '</table>' +
    '<p>' + form('add', 'เพิ่มพนักงาน: <input name="name" placeholder="ชื่อ"> ', 'เพิ่ม') + '</p>' +
    '<p>เพิ่มชื่อ → กด "คัดลอก" ลิงก์ตั้งค่า → ส่งให้เขาทาง LINE <b>ส่วนตัว</b> → เขาเปิดลิงก์แล้วสร้างบุ๊กมาร์ก</p>' +
    '<p style="color:#a00">ลิงก์หน้านี้เป็นของผู้ดูแลเท่านั้น อย่าแชร์</p>' + copyScript_());
}

function lineAdminSection_(form) {
  const info = lineReady_() ? lineInfo_() : null;
  const quota = info ? lineQuota_() : null;
  return '<h3>💬 LINE OA</h3>' +
    '<p>สถานะ: ' + (info ? '✅ เชื่อมแล้ว: <b>' + esc_(info.displayName) + '</b> (' + esc_(info.basicId) + ')' : '❌ ยังไม่ได้เชื่อม') + '</p>' +
    (quota ? '<p>ข้อความแจ้งงานเสร็จเดือนนี้: ใช้ไป ' + quota.used + ' / ' + quota.limit + ' (เกินนี้ระบบไม่ส่ง = ไม่เสียเงิน)</p>' : '') +
    form('line_token', '<p>Channel access token (long-lived) <input name="lineToken" type="password" size="28"></p>', 'บันทึก token') +
    '<p>Webhook URL (วางใน LINE Developers → Messaging API → Webhook URL):</p>' +
    '<input value="' + esc_(lineWebhookUrl_()) + '" readonly onclick="this.select()" size="40"> ' +
    '<button onclick="copy(this.previousElementSibling)">คัดลอก</button>' +
    (info ? '<p><a href="' + lineDb_().getUrl() + '" target="_blank">📊 เปิด Google Sheet ข้อมูลงานและลูกค้า LINE</a></p>' : '');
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
      'รับงาน: ให้ลูกค้าสแกน QR / งานเสร็จ: กด "แจ้งลูกค้าว่างานเสร็จ"</li></ol>' +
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
function collectorJs_(url, token) {
  return '(' + function (U, K) {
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
      [['token', K], ['text', text.slice(0, 300000)], ['page', location.href]].forEach(function (p) {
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
        say('❌ เปิดหน้ารายละเอียดงาน #' + no + ' ไม่ได้<br>ให้กด "ดูข้อมูล" เองก่อน แล้วกดบุ๊กมาร์ก LINE ลูกค้า อีกครั้ง');
      }
    }, 700);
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

function fmtMoney_(n) {
  return n % 1 === 0 ? String(n) : n.toFixed(2);
}

function esc_(s) {
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function escapeRe_(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}
