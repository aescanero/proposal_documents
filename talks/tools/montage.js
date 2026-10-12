// usage: node montage.js <out.png> <img1> <img2> ... (up to 4, shown 2x2 at half size)
const { chromium } = require(require('child_process').execSync('npm root -g').toString().trim() + '/playwright');
const path = require('path');
(async () => {
  const [out, ...imgs] = process.argv.slice(2);
  const html = '<body style="margin:0;background:#000;display:grid;grid-template-columns:640px 640px;gap:2px">' +
    imgs.map(i => `<img src="file://${path.resolve(i)}" style="width:640px;height:360px">`).join('') + '</body>';
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1282, height: 722 } });
  const f = path.resolve(out + '.html'); require('fs').writeFileSync(f, html);
  await p.goto('file://' + f);
  await p.waitForTimeout(200);
  await p.screenshot({ path: out });
  await b.close();
})();
