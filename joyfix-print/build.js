// สร้างโค้ดบุ๊กมาร์กบรรทัดเดียว (bookmarklet.txt) จากฟังก์ชันใน install.html
// รัน: node joyfix-print/build.js
const fs = require('fs');
const path = require('path');
const html = fs.readFileSync(path.join(__dirname, 'install.html'), 'utf8');
const fn = html.match(/<script id="src">([\s\S]*?)<\/script>/)[1]
  .replace(/\/\*[\s\S]*?\*\//g, '')
  .split('\n').map(l => l.trim()).filter(Boolean).join(' ');
const bm = 'javascript:(' + fn + ')();void 0';
if (bm.includes('%')) throw new Error('มีเครื่องหมาย % ในโค้ด: Chrome จะแปลงผิด');
fs.writeFileSync(path.join(__dirname, 'bookmarklet.txt'), bm + '\n');
console.log('bookmarklet.txt', bm.length, 'ตัวอักษร');
