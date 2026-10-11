// usage: node check.js <deck.html> <shotdir> [slide numbers to screenshot, comma separated]
const { chromium } = require(require('child_process').execSync('npm root -g').toString().trim() + '/playwright');
const path = require('path');
(async () => {
  const [file, shots, list] = process.argv.slice(2);
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
  const errors = [];
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', e => errors.push(String(e)));
  await page.goto('file://' + path.resolve(file));
  const n = await page.evaluate(() => document.querySelectorAll('section.slide').length);
  const problems = [];
  const want = new Set((list || '').split(',').filter(Boolean).map(Number));
  for (let i = 1; i <= n; i++) {
    await page.evaluate(i => { location.hash = '#' + i; }, i);
    await page.waitForTimeout(40);
    const r = await page.evaluate(() => {
      const s = document.querySelector('section.slide.active');
      const out = [];
      const sr = s.getBoundingClientRect();
      const k = sr.width / 1280;
      if (!s.querySelector('aside.notes') || !s.querySelector('aside.notes').textContent.trim()) out.push('no notes');
      if (s.scrollHeight > s.clientHeight + 2) out.push('slide scrollHeight ' + s.scrollHeight);
      for (const el of s.querySelectorAll('*')) {
        if (el.closest('aside.notes') || el.closest('svg') && el.tagName !== 'svg') continue;
        const b = el.getBoundingClientRect();
        if (b.width === 0 && b.height === 0) continue;
        if ((b.right - sr.left) / k > 1281 || (b.bottom - sr.top) / k > 721) {
          out.push('overflow <' + el.tagName.toLowerCase() + '> "' + (el.textContent || '').trim().slice(0, 40) + '" right=' + Math.round((b.right - sr.left) / k) + ' bottom=' + Math.round((b.bottom - sr.top) / k));
          break;
        }
        if (['PRE', 'TD', 'P', 'LI', 'DIV'].includes(el.tagName) && el.scrollWidth > el.clientWidth + 2 && getComputedStyle(el).overflow !== 'visible') {
          out.push('clipped <' + el.tagName.toLowerCase() + '> "' + el.textContent.trim().slice(0, 40) + '"'); break;
        }
      }
      const h = s.querySelector('h1,h2');
      return { title: h ? h.textContent.trim() : '', out };
    });
    if (r.out.length) problems.push(i + ' [' + r.title + ']: ' + r.out.join('; '));
    if (want.has(i) || want.has(0)) await page.screenshot({ path: path.join(shots, path.basename(file, '.html') + '-' + String(i).padStart(2, '0') + '.png') });
  }
  console.log(JSON.stringify({ slides: n, errors, problems }, null, 1));
  await browser.close();
})();
