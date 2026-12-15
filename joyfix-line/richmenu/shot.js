const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 2500, height: 1686 }, deviceScaleFactor: 1 });
  await p.goto('file://' + __dirname + '/menu.html'); await p.waitForLoadState('networkidle'); await p.evaluate(() => document.fonts.ready);
  const out = __dirname + '/';
  await p.locator('#large').screenshot({ path: out + 'richmenu-large-2500x1686.jpg', type: 'jpeg', quality: 90 });
  await p.locator('#compact').screenshot({ path: out + 'richmenu-compact-2500x843.jpg', type: 'jpeg', quality: 90 });
  await b.close();
})();
