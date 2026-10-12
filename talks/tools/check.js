// usage: node check.js <deck.html> <shotdir> [slide numbers to screenshot, comma separated; 0 = all, -1 = only the touch and no-JS views]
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
  // Touch (an iPad-sized viewport): tap the right third, swipe left, swipe right, centre tap shows the toolbar, notes open in the page.
  const tctx = await browser.newContext({ viewport: { width: 1180, height: 820 }, hasTouch: true, isMobile: true });
  const tp = await tctx.newPage();
  tp.on('pageerror', e => errors.push('touch: ' + e));
  await tp.goto('file://' + path.resolve(file));
  const at = () => tp.evaluate(() => location.hash || '#1');
  const cdp = await tctx.newCDPSession(tp);
  const swipe = async (x0, x1) => {
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: x0, y: 410 }] });
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: (x0 + x1) / 2, y: 412 }] });
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: x1, y: 414 }] });
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    await tp.waitForTimeout(60);
  };
  await tp.touchscreen.tap(1100, 120); await tp.waitForTimeout(60);
  if (await at() !== '#2') problems.push('touch: tap on the right third did not move to slide 2 (' + await at() + ')');
  await swipe(900, 300);
  if (await at() !== '#3') problems.push('touch: swipe left did not move to slide 3 (' + await at() + ')');
  await swipe(300, 900);
  if (await at() !== '#2') problems.push('touch: swipe right did not move back to slide 2 (' + await at() + ')');
  await tp.evaluate(() => document.body.classList.remove('bar-on'));
  await tp.touchscreen.tap(590, 60); await tp.waitForTimeout(60);
  if (!await tp.evaluate(() => getComputedStyle(document.getElementById('toolbar')).display !== 'none')) problems.push('touch: centre tap did not show the toolbar');
  await tp.locator('#toolbar button').nth(2).tap(); await tp.waitForTimeout(60);
  if (!await tp.evaluate(() => document.body.classList.contains('notes-open') && document.querySelector('#drawer .body').textContent.trim().length > 0)) problems.push('touch: the notes button did not open the notes drawer');
  if (shots && (want.has(0) || want.has(-1))) await tp.screenshot({ path: path.join(shots, path.basename(file, '.html') + '-touch.png') });
  await tctx.close();

  // Without JavaScript (a file preview): every slide visible.
  const nctx = await browser.newContext({ viewport: { width: 1024, height: 768 }, javaScriptEnabled: false });
  const np = await nctx.newPage();
  await np.goto('file://' + path.resolve(file));
  const vis = await np.evaluate(() => Array.from(document.querySelectorAll('section.slide')).filter(s => getComputedStyle(s).display !== 'none').length);
  if (vis !== n) problems.push('no-js: ' + vis + ' of ' + n + ' slides visible');
  if (shots && (want.has(0) || want.has(-1))) await np.screenshot({ path: path.join(shots, path.basename(file, '.html') + '-nojs.png') });
  await nctx.close();

  console.log(JSON.stringify({ slides: n, errors, problems }, null, 1));
  await browser.close();
})();
