// สร้างโค้ดบุ๊กมาร์กบรรทัดเดียว (bookmarklet.txt) จากฟังก์ชันใน install.html
// รัน: npm i --no-save terser@5 && node joyfix-print/build.js   (ไม่มี terser = รวมบรรทัดเฉย ๆ ยาวกว่า)
const fs = require('fs');
const path = require('path');
const html = fs.readFileSync(path.join(__dirname, 'install.html'), 'utf8');
const src = html.match(/<script id="src">([\s\S]*?)<\/script>/)[1];

(async () => {
  let body;
  try {
    const { minify } = require('terser');
    const out = await minify('(' + src.trim() + ')()', {
      compress: { passes: 2 }, mangle: true,
      format: { ascii_only: false, quote_style: 1, semicolons: true },
    });
    body = out.code;
  } catch (e) {
    if (e.code !== 'MODULE_NOT_FOUND') throw e;
    body = '(' + src.replace(/\/\*[\s\S]*?\*\//g, '').split('\n').map(l => l.trim()).filter(Boolean).join(' ') + ')();';
  }
  const bm = 'javascript:' + body + 'void 0';
  if (bm.includes('%')) throw new Error('มีเครื่องหมาย % ในโค้ด: Chrome จะแปลงผิด');
  fs.writeFileSync(path.join(__dirname, 'bookmarklet.txt'), bm + '\n');
  console.log('bookmarklet.txt', bm.length, 'ตัวอักษร');
})();
