// จำลอง Google Apps Script ขั้นต่ำ ใช้ทดสอบ Code.gs ด้วย Node (ไม่ต้องมีบัญชี Google / LINE)
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

function makeSheet(name) {
  const data = [];
  let maxCols = 26;
  const sh = {
    name, data,
    getName: () => name,
    getLastRow: () => data.length,
    getLastColumn: () => data.reduce((m, r) => Math.max(m, r.length), 0),
    getMaxColumns: () => maxCols,
    insertColumnsAfter: (a, n) => { maxCols += n; },
    setFrozenRows: () => sh,
    setName: (n) => { sh.name = n; return sh; },
    appendRow: (row) => { data.push(row.map(v => String(v).replace(/^'/, ''))); return sh; },
    getDataRange: () => ({
      getDisplayValues: () => {
        const w = sh.getLastColumn();
        return data.map(r => { const x = r.slice(); while (x.length < w) x.push(''); return x; });
      },
    }),
    getRange: (row, col, nr, nc) => ({
      setNumberFormat() { return this; },
      getDisplayValues: () => [Array.from({ length: nc }, (_, j) => ((data[row - 1] || [])[col - 1 + j] || ''))],
      setValues: (vals) => {
        if (col - 1 + nc > maxCols) throw new Error('out of columns');
        while (data.length < row) data.push([]);
        const r = data[row - 1];
        vals[0].forEach((v, j) => { r[col - 1 + j] = String(v); });
      },
    }),
  };
  return sh;
}

function makeEnv(opts = {}) {
  const props = {};
  const cache = {};
  const sheets = {};
  const fetches = [];
  const mails = [];
  const triggers = [];
  let clock = opts.now || new Date('2026-12-16T10:00:00+07:00');
  const fmt = (d, tz, f) => {
    const t = new Date(d.getTime() + 7 * 3600e3); // Asia/Bangkok
    const map = { yyyy: t.getUTCFullYear(), M: t.getUTCMonth() + 1, d: t.getUTCDate(), HH: String(t.getUTCHours()).padStart(2, '0'),
      H: t.getUTCHours(), mm: String(t.getUTCMinutes()).padStart(2, '0'), m: t.getUTCMinutes() };
    return f.replace(/yyyy|HH|mm|M|d|H|m/g, k => map[k]);
  };
  const ss = {
    getId: () => 'SHEET1', getUrl: () => 'https://docs.google.com/spreadsheets/d/SHEET1',
    getSheets: () => Object.values(sheets),
    getSheetByName: n => Object.values(sheets).find(s => s.name === n) || null,
    insertSheet: n => (sheets[n] = makeSheet(n)),
  };
  const lineReplies = opts.lineReply || (() => ({ code: 200, body: {} }));
  const ctx = {
    console,
    PropertiesService: { getScriptProperties: () => ({
      getProperty: k => (k in props ? props[k] : null), setProperty: (k, v) => { props[k] = String(v); },
      deleteProperty: k => { delete props[k]; } }) },
    CacheService: { getScriptCache: () => ({ get: k => cache[k] || null, put: (k, v) => { cache[k] = v; }, remove: k => { delete cache[k]; } }) },
    LockService: { getScriptLock: () => ({ waitLock() {}, releaseLock() {} }) },
    SpreadsheetApp: {
      create: () => { sheets.first = makeSheet('Sheet1'); return ss; },
      openById: () => { if (!Object.keys(sheets).length) throw new Error('none'); return ss; },
    },
    Utilities: {
      computeHmacSha256Signature: (v, k) => Array.from(crypto.createHmac('sha256', k).update(v).digest()).map(b => b > 127 ? b - 256 : b),
      base64EncodeWebSafe: bytes => Buffer.from(bytes.map(b => (b + 256) % 256)).toString('base64').replace(/\+/g, '-').replace(/\//g, '_'),
      getUuid: () => crypto.randomUUID(),
      formatDate: fmt,
    },
    Session: { getScriptTimeZone: () => 'Asia/Bangkok' },
    ScriptApp: {
      getService: () => ({ getUrl: () => 'https://script.google.com/macros/s/X/exec' }),
      getProjectTriggers: () => triggers.map(h => ({ getHandlerFunction: () => h })),
      newTrigger: h => ({ timeBased: () => ({ everyMinutes: () => ({ create: () => triggers.push(h) }) }) }),
    },
    UrlFetchApp: { fetch: (url, o) => {
      const body = o.payload ? (typeof o.payload === 'string' ? JSON.parse(o.payload) : o.payload) : null;
      fetches.push({ url, method: o.method, body });
      const r = lineReplies(url, body);
      return { getResponseCode: () => r.code, getContentText: () => JSON.stringify(r.body) };
    } },
    MailApp: { sendEmail: (to, subject, body) => mails.push({ to, subject, body }) },
    ContentService: {
      MimeType: { JAVASCRIPT: 'js' },
      createTextOutput: t => ({ text: t, setMimeType() { return this; } }),
    },
    HtmlService: { createHtmlOutput: h => ({ html: h, setTitle() { return this; } }) },
    Logger: { log: (...a) => (opts.quiet ? null : console.log(...a)) },
  };
  // นาฬิกาจำลอง
  const RealDate = Date;
  ctx.Date = class extends RealDate { constructor(...a) { if (a.length) super(...a); else super(clock.getTime()); } static now() { return clock.getTime(); } };
  vm.createContext(ctx);
  const code = fs.readFileSync(path.join(__dirname, '..', 'Code.gs'), 'utf8');
  vm.runInContext(code + '\n;this.__g = (n) => eval(n);', ctx);
  return {
    ctx, props, sheets, fetches, mails, triggers,
    g: n => ctx.__g(n),
    setNow: d => { clock = d; },
    sheet: n => ss.getSheetByName(n),
  };
}

module.exports = { makeEnv };
