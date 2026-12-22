/* HACHIMAN STUDIO — site behaviour (no dependencies).
   頁面內容都由 tools/build_site.py 產生，沒有這支程式也看得到；這裡只負責選單、篩選、作品視窗與瀏覽次數。 */
(function () {
  'use strict';

  var DATA = window.HS_DATA || {};
  var SITE = DATA.site || {};
  var html = document.documentElement;
  html.classList.remove('no-js');

  /* <html lang="en"> 的頁面用英文；data-root 是回到網站根目錄的相對路徑 */
  var EN = /^en/i.test(html.lang);
  var ROOT = html.getAttribute('data-root') || '';
  function u(p) { return /^([a-z]+:|\/|#)/i.test(p) ? p : ROOT + p; }
  var STR = EN
    ? { shot: ' screenshot', more: 'More screenshots', nth: function (n) { return 'Screenshot ' + n; }, found: function (n) { return n + (n === 1 ? ' item shown' : ' items shown'); }, table: 'Table', role: 'My part', points: 'Highlights', stack: 'Technology', closed: 'This project is not public. You are welcome to email about it.', tab: ' (opens in a new tab)', sep: ' · ' }
    : { shot: '畫面', more: '更多畫面', nth: function (n) { return '第 ' + n + ' 張畫面'; }, found: function (n) { return '顯示 ' + n + ' 項'; }, table: '表格', role: '負責的部分', points: '重點', stack: '技術', closed: '這個專案沒有公開，想了解細節歡迎來信。', tab: '（另開分頁）', sep: '・' };

  function all(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  /* ---------- 手機選單 ---------- */
  var toggle = document.querySelector('.nav-toggle');
  var nav = document.getElementById('nav');
  if (toggle && nav) {
    var setNav = function (open) {
      nav.classList.toggle('open', open);
      toggle.setAttribute('aria-expanded', String(open));
    };
    toggle.addEventListener('click', function () { setNav(!nav.classList.contains('open')); });
    nav.addEventListener('click', function (e) { if (e.target.closest('a')) setNav(false); });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && nav.classList.contains('open')) { setNav(false); toggle.focus(); }
    });
    // 用鍵盤跳出頁首時收起選單。滑鼠或手指點別處不收：版面一動就會點錯地方
    var header = toggle.closest('.site-header');
    document.addEventListener('focusin', function (e) {
      if (nav.classList.contains('open') && !header.contains(e.target) && e.target.matches(':focus-visible')) setNav(false);
    });
  }

  all('[data-year]').forEach(function (el) { el.textContent = new Date().getFullYear(); });

  /* 可以左右滑的表格：讓鍵盤也停得到、滑得動，螢幕報讀器用前面的小標題稱呼它 */
  all('.table-scroll').forEach(function (box) {
    var h = box.previousElementSibling;
    while (h && !/^H[23]$/.test(h.tagName)) h = h.previousElementSibling;
    box.tabIndex = 0;
    box.setAttribute('role', 'region');
    box.setAttribute('aria-label', (h ? h.textContent + STR.sep : '') + STR.table);
  });

  /* ---------- 篩選（遊戲庫、最新消息、作品案例）----------
     按鈕的 data-key／data-value 對應項目上的 data-<key>；選的條件會寫進網址，可以分享。 */
  all('[data-filterable]').forEach(function (box) {
    var chips = all('.chip', box);
    if (!chips.length) return;
    var keys = chips.map(function (c) { return c.dataset.key; }).filter(function (k, i, a) { return a.indexOf(k) === i; });
    var items = all('li', box).filter(function (li) { return keys.some(function (k) { return li.hasAttribute('data-' + k); }); });
    var groups = all('[data-group]', box);
    var empty = box.querySelector('[data-empty]');
    var status = box.querySelector('[role="status"]');   // 篩選後讓螢幕報讀器唸出結果
    var state = {};

    function apply() {
      var shown = 0;
      items.forEach(function (li) {
        var ok = keys.every(function (k) { return !state[k] || li.getAttribute('data-' + k) === state[k]; });
        li.hidden = !ok;
        if (ok) shown += 1;
      });
      groups.forEach(function (g) { g.hidden = !items.some(function (li) { return !li.hidden && g.contains(li); }); });
      if (empty) empty.hidden = shown > 0;
      all('.library', box).forEach(function (l) { l.classList.toggle('filtered', shown < items.length); });
      chips.forEach(function (c) { c.setAttribute('aria-pressed', String((state[c.dataset.key] || '') === c.dataset.value)); });
      return shown;
    }

    var asked = new URLSearchParams(location.search);
    keys.forEach(function (k) {
      var v = asked.get(k) || '';
      state[k] = chips.some(function (c) { return c.dataset.key === k && c.dataset.value === v; }) ? v : '';
    });
    apply();

    box.addEventListener('click', function (e) {
      var c = e.target.closest('.chip');
      if (!c) return;
      state[c.dataset.key] = c.dataset.value;
      var shown = apply();
      if (status) status.textContent = !shown && empty ? empty.textContent : STR.found(shown);
      var q = new URLSearchParams();
      keys.forEach(function (k) { if (state[k]) q.set(k, state[k]); });
      history.replaceState(null, '', location.pathname + (q.toString() ? '?' + q : ''));
    });
  });

  /* 連到某一則消息，而它收在「更早的紀錄」裡時，把那一段打開 */
  function openTarget() {
    var el = location.hash.length > 1 && document.getElementById(decodeURIComponent(location.hash.slice(1)));
    var box = el && el.closest('details');
    if (box && !box.open) { box.open = true; el.scrollIntoView(); }
  }
  openTarget();
  window.addEventListener('hashchange', openTarget);

  /* ---------- 作品視窗 ---------- */
  var WORKS = DATA.works || [];
  var MOVED = { avalon: 'games/havalon.html' };
  var dlg = document.querySelector('dialog.work-dialog');
  var lastFocus = null;

  function openWork(id) {
    var w = WORKS.filter(function (x) { return x.id === id; })[0];
    if (!w || !dlg || typeof dlg.showModal !== 'function') return false;
    var pics = w.gallery && w.gallery.length > 1 ? w.gallery : [];
    dlg.querySelector('.dlg-content').innerHTML =
      '<div class="dlg-cover"><img data-dlg-main src="' + esc(u(w.cover)) + '" alt="' + esc(w.title + STR.shot) + '" width="1280" height="800"></div>' +
      (pics.length ? '<div class="dlg-gallery" role="group" aria-label="' + STR.more + '">' + pics.map(function (g, i) {
        return '<button type="button" class="dlg-thumb" data-src="' + esc(u(g)) + '" aria-pressed="' + (i === 0) + '" aria-label="' + STR.nth(i + 1) + '"><img src="' + esc(u(g)) + '" alt="" width="104" height="64"></button>';
      }).join('') + '</div>' : '') +
      '<div class="dlg-body">' +
      '<h2 id="dlg-title">' + esc(w.title) + '</h2>' +
      '<span class="work-meta">' + [w.category, w.year, w.origin, w.status, w.access].filter(Boolean).map(esc).join(STR.sep) + '</span>' +
      '<p>' + esc(w.summary) + '</p>' +
      '<h3>' + STR.role + '</h3><p>' + esc(w.role) + '</p>' +
      '<h3>' + STR.points + '</h3><ul class="points">' + w.highlights.map(function (h) { return '<li>' + esc(h) + '</li>'; }).join('') + '</ul>' +
      '<h3>' + STR.stack + '</h3><ul class="tags">' + w.stack.map(function (t) { return '<li class="tag">' + esc(t) + '</li>'; }).join('') + '</ul>' +
      (w.note ? '<p class="dlg-note">' + esc(w.note) + '</p>' : '') +
      (w.links.length ? '<div class="actions">' + w.links.map(function (l, i) {
        return '<a class="btn ' + (i === 0 ? 'btn-primary' : 'btn-line') + '" href="' + esc(u(l.href)) + '" target="_blank" rel="noopener">' + esc(l.label) + '<span class="sr">' + STR.tab + '</span></a>';
      }).join('') + '</div>' : (w.note ? '' : '<p class="dlg-note">' + STR.closed + '</p>')) +
      '</div>';
    lastFocus = document.activeElement;
    dlg.showModal();
    dlg.scrollTop = 0;
    return true;
  }
  if (dlg) {
    dlg.addEventListener('close', function () {
      if (/^#work-/.test(location.hash)) history.replaceState(null, '', location.pathname + location.search);
      if (lastFocus && lastFocus.focus) lastFocus.focus({ preventScroll: true });
    });
    dlg.addEventListener('click', function (e) {
      var t = e.target.closest('.dlg-thumb');
      if (t) {
        dlg.querySelector('[data-dlg-main]').src = t.dataset.src;
        all('.dlg-thumb', dlg).forEach(function (b) { b.setAttribute('aria-pressed', String(b === t)); });
      } else if (e.target === dlg || e.target.closest('.dlg-close')) {
        dlg.close();
      }
    });
    document.addEventListener('click', function (e) {
      var a = e.target.closest('a[data-work]');
      if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
      if (openWork(a.dataset.work)) {
        e.preventDefault();
        history.replaceState(null, '', '#work-' + a.dataset.work);
      }
    });
    var m = location.hash.match(/^#work-([\w-]+)$/);
    // 搬到遊戲庫的舊作品：以前分享出去的連結改到新的介紹頁
    if (m && MOVED[m[1]]) location.replace(MOVED[m[1]]);
    else if (m) openWork(m[1]);
  }

  /* ---------- 遊戲畫面：點開看大圖（沒有這支程式時，連結會直接開圖片） ---------- */
  var shots = all('.shots a');
  var viewer = document.querySelector('dialog.shot-dialog');
  if (viewer && shots.length && typeof viewer.showModal === 'function') {
    var at = 0;
    var showShot = function (i) {
      at = (i + shots.length) % shots.length;
      var alt = shots[at].querySelector('img').alt;
      viewer.querySelector('img').src = shots[at].href;
      viewer.querySelector('img').alt = alt;
      viewer.querySelector('figcaption').textContent = (at + 1) + ' / ' + shots.length + STR.sep + alt;
    };
    shots.forEach(function (a, i) {
      a.addEventListener('click', function (e) {
        if (e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
        e.preventDefault();
        showShot(i);
        viewer.showModal();
      });
    });
    viewer.addEventListener('click', function (e) {
      var step = e.target.closest('[data-step]');
      if (step) showShot(at + Number(step.dataset.step));
      else if (e.target === viewer || e.target.closest('[data-close]')) viewer.close();
    });
    viewer.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowLeft') showShot(at - 1);
      if (e.key === 'ArrowRight') showShot(at + 1);
    });
    viewer.addEventListener('close', function () { shots[at].focus({ preventScroll: true }); });
  }

  /* ---------- 瀏覽次數（GoatCounter：不用 Cookie，不需要同意視窗） ---------- */
  var code = /^[a-z0-9-]+$/i.test(SITE.goatcounter || '') ? SITE.goatcounter.toLowerCase() : '';
  var isLocal = /^(localhost|127\.|0\.0\.0\.0|\[::1\])/.test(location.hostname) || location.protocol === 'file:';
  if (code && !isLocal) {
    var gc = document.createElement('script');
    gc.async = true;
    gc.src = 'https://gc.zgo.at/count.js';
    gc.setAttribute('data-goatcounter', 'https://' + code + '.goatcounter.com/count');
    document.head.appendChild(gc);
    // 頁尾的累計瀏覽數（全站總計）；讀不到時保持隱藏
    all('[data-visits]').forEach(function (el) {
      if (!window.fetch) return;
      fetch('https://' + code + '.goatcounter.com/counter/TOTAL.json')
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) {
          if (!d || !d.count) return;
          el.querySelector('[data-visits-count]').textContent = String(d.count).replace(/\s/g, ',');
          el.hidden = false;
        })
        .catch(function () { /* 統計服務暫時連不上時不顯示 */ });
    });
  }
})();
