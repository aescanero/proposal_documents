(() => {
  const stage = document.getElementById('stage');
  const slides = Array.from(document.querySelectorAll('section.slide'));
  const bar = document.getElementById('progress');
  const total = slides.length;
  const L = {"prev":"Previous","next":"Next","overview":"Overview","notes":"Notes","fullscreen":"Fullscreen","close":"Close","back":"Back"};
  const help = document.getElementById('help');
  const canFull = !!document.documentElement.requestFullscreen;
  let cur = 0, presenter = null, started = null, touch = matchMedia('(pointer: coarse)').matches, hideTimer = null;
  document.documentElement.classList.add('js');
  slides.forEach((s, i) => s.dataset.n = (i + 1) + ' / ' + total);

  function fit() {
    if (document.body.classList.contains('overview')) return;
    const w = document.documentElement.clientWidth, h = document.documentElement.clientHeight;
    const k = Math.min(w / 1280, h / 720);
    stage.style.transform = 'translate(' + (w - 1280 * k) / 2 + 'px, ' + (h - 720 * k) / 2 + 'px) scale(' + k + ')';
  }
  function title(s) { const h = s && s.querySelector('h1, h2'); return h ? h.textContent.trim() : ''; }
  function notes(s) { const n = s && s.querySelector('aside.notes'); return n ? n.innerHTML : '<i>No notes.</i>'; }

  function go(i, push) {
    cur = Math.max(0, Math.min(total - 1, i));
    slides.forEach((s, j) => s.classList.toggle('active', j === cur));
    bar.style.width = ((cur + 1) / total * 100) + '%';
    if (push !== false) try { history.replaceState(null, '', '#' + (cur + 1)); } catch (e) { /* sandboxed frame */ }
    renderPresenter();
    renderDrawer();
  }
  function fromHash() { const n = parseInt(location.hash.slice(1), 10); return isNaN(n) ? 0 : n - 1; }

  function renderPresenter() {
    if (!presenter || presenter.closed) return;
    const d = presenter.document;
    d.getElementById('cur').textContent = (cur + 1) + ' / ' + total + ' — ' + title(slides[cur]);
    d.getElementById('next').textContent = cur + 1 < total ? 'Next: ' + title(slides[cur + 1]) : 'Last slide';
    d.getElementById('notes').innerHTML = notes(slides[cur]);
  }
  function renderDrawer() {
    if (document.body.classList.contains('notes-open')) drawer.querySelector('.body').innerHTML = notes(slides[cur]);
  }
  function openPresenter() {
    if (touch) { toggleNotes(); return; }
    try { presenter = window.open('', 'presenter', 'width=900,height=650'); } catch (e) { presenter = null; }
    if (!presenter) { toggleNotes(); return; }  // popup blocked: notes in the page instead
    started = started || Date.now();
    const d = presenter.document;
    d.open();
    d.write('<!doctype html><meta charset="utf-8"><title>Presenter — ' + document.title + '</title>' +
      '<style>body{background:#0f1419;color:#e8edf2;font:18px/1.5 system-ui,sans-serif;margin:0;padding:20px 28px}' +
      '#cur{font-size:22px;font-weight:600}#next{color:#9aabbc;margin:6px 0 14px}#clock{float:right;font:600 28px ui-monospace,monospace;color:#6cb4ff}' +
      '#notes{font-size:22px;line-height:1.5;border-top:1px solid #2e3d4c;padding-top:14px}#notes p{margin:0 0 12px}code{background:#1e2a36;padding:1px 5px;border-radius:4px}' +
      '.hint{color:#6b7d8f;font-size:14px;margin-top:20px}</style>' +
      '<div id="clock">00:00</div><div id="cur"></div><div id="next"></div><div id="notes"></div>' +
      '<div class="hint">←/→ to move (focus either window) · the timer starts when this window first opens</div>');
    d.close();
    d.addEventListener('keydown', key);
    const tick = () => {
      if (presenter.closed) return;
      const s = Math.floor((Date.now() - started) / 1000);
      d.getElementById('clock').textContent = String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0');
      setTimeout(tick, 1000);
    };
    tick();
    renderPresenter();
  }
  function toggleOverview() {
    const on = document.body.classList.toggle('overview');
    if (on) { stage.style.transform = 'none'; slides[cur].scrollIntoView({ block: 'center' }); } else fit();
  }
  function key(e) {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const k = e.key;
    if (['ArrowRight', 'ArrowDown', 'PageDown', ' ', 'Enter'].includes(k)) { e.preventDefault(); go(cur + 1); }
    else if (['ArrowLeft', 'ArrowUp', 'PageUp', 'Backspace'].includes(k)) { e.preventDefault(); go(cur - 1); }
    else if (k === 'Home') go(0);
    else if (k === 'End') go(total - 1);
    else if (k === 'n' || k === 'N') openPresenter();
    else if (k === 'o' || k === 'O' || k === 'Escape') toggleOverview();
    else if (k === 'p' || k === 'P') window.print();
    else if (k === 'f' || k === 'F') toggleFull();
  }
  function toggleFull() {
    if (!canFull) return;  // Safari on iPhone and iPad has no document fullscreen
    const r = !document.fullscreenElement ? document.documentElement.requestFullscreen() : document.exitFullscreen();
    if (r && r.catch) r.catch(() => {});  // refused inside a frame without allowfullscreen
  }
  function toggleNotes() {
    document.body.classList.toggle('notes-open');
    renderDrawer();
  }

  // Touch: in-page notes drawer, a toolbar that hides itself, swipe and tap zones.
  const drawer = document.createElement('div');
  drawer.id = 'drawer';
  drawer.innerHTML = '<button type="button" class="x" aria-label="' + L.close + '">×</button><div class="body"></div>';
  drawer.querySelector('.x').addEventListener('click', toggleNotes);
  document.body.appendChild(drawer);
  const bar2 = document.createElement('div');
  bar2.id = 'toolbar';
  const btn = (label, text, fn) => {
    const b = document.createElement('button');
    b.type = 'button'; b.textContent = text; b.setAttribute('aria-label', label); b.title = label;
    b.addEventListener('click', e => { e.stopPropagation(); fn(); showBar(); });
    bar2.appendChild(b);
  };
  if (document.referrer && history.length > 1) btn(L.back, '↩', () => history.back());  // opened from an index page
  btn(L.prev, '‹', () => go(cur - 1));
  btn(L.overview, '▦', toggleOverview);
  btn(L.notes, L.notes, toggleNotes);
  if (canFull) btn(L.fullscreen, '⛶', toggleFull);
  btn(L.next, '›', () => go(cur + 1));
  document.body.appendChild(bar2);
  function showBar() {
    document.body.classList.add('bar-on');
    clearTimeout(hideTimer);
    hideTimer = setTimeout(() => document.body.classList.remove('bar-on'), 4000);
  }
  function setTouch() {
    if (document.body.classList.contains('touch')) return;
    touch = true;
    document.body.classList.add('touch');
    if (help.dataset.touch) help.textContent = help.dataset.touch;
  }
  let t0 = null;
  document.addEventListener('touchstart', e => {
    setTouch();
    const t = e.changedTouches[0];
    t0 = { x: t.clientX, y: t.clientY };
  }, { passive: true });
  document.addEventListener('touchend', e => {
    if (!t0) return;
    const t = e.changedTouches[0], dx = t.clientX - t0.x, dy = t.clientY - t0.y;
    t0 = null;
    if (document.body.classList.contains('overview')) return;  // a tap there selects a slide (click handler)
    if (e.target.closest('#toolbar, #drawer, a, button')) return;
    if (Math.abs(dx) >= 50 && Math.abs(dx) > 1.5 * Math.abs(dy)) { go(cur + (dx < 0 ? 1 : -1)); return; }
    if (Math.abs(dx) > 10 || Math.abs(dy) > 10) return;
    if (e.target.closest('pre, table')) return;  // let people point at code and tables
    const third = window.innerWidth / 3;
    if (t.clientX > 2 * third) go(cur + 1);
    else if (t.clientX < third) go(cur - 1);
    else if (document.body.classList.contains('bar-on')) { clearTimeout(hideTimer); document.body.classList.remove('bar-on'); }
    else showBar();
    e.preventDefault();  // no synthetic click, no double-tap zoom
  });
  slides.forEach((s, i) => s.addEventListener('click', () => {
    if (document.body.classList.contains('overview')) { toggleOverview(); go(i); }
  }));
  document.addEventListener('keydown', key);
  window.addEventListener('resize', fit);
  window.addEventListener('hashchange', () => go(fromHash(), false));
  if (touch) { setTouch(); showBar(); }
  fit();
  go(fromHash(), false);
  if (new URLSearchParams(location.search).has('print')) setTimeout(() => window.print(), 300);
})();
