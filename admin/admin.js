/* HACHIMAN STUDIO 內容後台（純前端，沒有後端）
 *
 * - 讀寫 content/ 裡的 site.json（頁面文字）、games.json（遊戲）、news.json（消息與更新日誌）、works.json（作品），
 *   以及 assets/img/ 的圖片，透過 GitHub API 直接提交到儲存庫。
 * - 提交後由 .github/workflows/build.yml 執行 tools/build_site.py 重新產生網站。
 * - 權杖只送到 api.github.com；預設存在 sessionStorage（關閉分頁就忘記），勾「記住」才放 localStorage。
 */
(function () {
  'use strict';

  var API = 'https://api.github.com';
  var FILES = { site: 'content/site.json', games: 'content/games.json', news: 'content/news.json', works: 'content/works.json' };
  var KEYS = Object.keys(FILES);
  var DRAFT_KEY = 'hs-admin-draft-2';   // 2026-12 改版後的資料格式，不讀更早的草稿
  var MAX_IMG = 1600;      // 上傳圖片的最大寬度（px）
  var IMG_QUALITY = 0.8;   // WebP 品質

  var $ = function (s, r) { return (r || document).querySelector(s); };
  var state = {
    cfg: null,            // { token, owner, repo, branch } ；本機模式時 token 為空
    data: {},             // { site, games, news, works }
    saved: {},            // 上次載入／儲存時的 JSON 字串，用來判斷有沒有修改
    sha: {},              // 載入時的檔案 sha，用來偵測別人同時修改
    images: {},           // 待上傳的圖片 { path: { blob, url } }
    section: 'news',
    item: null            // 正在編輯的消息／遊戲／作品 index
  };

  /* ================= 小工具 ================= */
  function h(tag, attrs) {
    var el = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      var v = attrs[k];
      if (v == null || v === false) return;
      if (k === 'text') el.textContent = v;
      else if (k === 'class') el.className = v;
      else if (k.slice(0, 2) === 'on') el.addEventListener(k.slice(2), v);
      else if (k in el && k !== 'list' && k !== 'type') el[k] = v;
      else el.setAttribute(k, v === true ? '' : v);
    });
    (function add(c) {
      if (c == null || c === false) return;
      if (Array.isArray(c)) c.forEach(add);
      else el.appendChild(typeof c === 'string' ? document.createTextNode(c) : c);
    })(Array.prototype.slice.call(arguments, 2));
    return el;
  }
  function bi(zh, en) { return { zh: zh || '', en: en || '' }; }
  function clone(o) { return JSON.parse(JSON.stringify(o)); }
  function setStatus(msg, kind) { var s = $('#status'); s.textContent = msg || ''; s.className = 'status' + (kind ? ' ' + kind : ''); }
  function b64ToUtf8(b64) { var bin = atob(b64.replace(/\s/g, '')); var bytes = new Uint8Array(bin.length); for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i); return new TextDecoder().decode(bytes); }
  function bytesToB64(bytes) { var s = ''; for (var i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000)); return btoa(s); }
  function utf8ToB64(str) { return bytesToB64(new TextEncoder().encode(str)); }
  function json(o) { return JSON.stringify(o, null, 2) + '\n'; }
  function kb(n) { return n < 1024 * 1024 ? Math.round(n / 1024) + ' KB' : (n / 1024 / 1024).toFixed(1) + ' MB'; }
  function imgSrc(path) { return state.images[path] ? state.images[path].url : (/^(https?:)?\/\//.test(path) ? path : '../' + path); }

  /* ================= GitHub API ================= */
  function gh(path, opts) {
    opts = opts || {};
    var c = state.cfg;
    return fetch(API + path.replace('{repo}', 'repos/' + encodeURIComponent(c.owner) + '/' + encodeURIComponent(c.repo)), {
      method: opts.method || 'GET',
      headers: { Authorization: 'Bearer ' + c.token, Accept: 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28' },
      body: opts.body ? JSON.stringify(opts.body) : undefined,
      cache: 'no-store'
    }).then(function (r) {
      if (r.status === 204) return null;
      return r.json().catch(function () { return {}; }).then(function (d) {
        if (!r.ok) { var e = new Error(d.message || ('HTTP ' + r.status)); e.status = r.status; throw e; }
        return d;
      });
    });
  }
  function readFile(path) {
    var c = state.cfg;
    if (!c.token) {
      return fetch('../' + path, { cache: 'no-store' }).then(function (r) { if (!r.ok) throw new Error(path + ' 讀取失敗'); return r.text(); })
        .then(function (t) { return { text: t, sha: null }; });
    }
    // 走 Git Data API 讀 blob，不受 contents API 1 MB 的限制
    return gh('/{repo}/contents/' + path + '?ref=' + encodeURIComponent(c.branch)).then(function (d) {
      if (d.content) return { text: b64ToUtf8(d.content), sha: d.sha };
      return gh('/{repo}/git/blobs/' + d.sha).then(function (b) { return { text: b64ToUtf8(b.content), sha: d.sha }; });
    });
  }

  /* ================= 登入 ================= */
  function loadCfg() {
    var raw = null;
    try { raw = sessionStorage.getItem('hs-admin') || localStorage.getItem('hs-admin'); } catch (e) { /* 無法使用儲存空間 */ }
    try { return raw ? JSON.parse(raw) : null; } catch (e) { return null; }
  }
  function saveCfg(cfg, remember) {
    try {
      sessionStorage.removeItem('hs-admin'); localStorage.removeItem('hs-admin');
      (remember ? localStorage : sessionStorage).setItem('hs-admin', JSON.stringify(cfg));
    } catch (e) { /* 儲存空間不可用時只在這次頁面中有效 */ }
  }
  function showLogin(err) {
    $('#app').hidden = true; $('#login').hidden = false;
    var e = $('#login-error'); e.hidden = !err; e.textContent = err || '';
    var cfg = loadCfg();
    if (cfg) { $('#owner').value = cfg.owner; $('#repo').value = cfg.repo; $('#branch').value = cfg.branch; }
  }
  $('#login-form').addEventListener('submit', function (ev) {
    ev.preventDefault();
    var cfg = { token: $('#token').value.trim(), owner: $('#owner').value.trim(), repo: $('#repo').value.trim(), branch: $('#branch').value.trim() || 'main' };
    state.cfg = cfg;
    $('#login-error').hidden = true;
    gh('/{repo}').then(function (r) {
      if (r.permissions && !r.permissions.push) throw new Error('這個權杖沒有寫入權限，請把 Contents 設為 Read and write。');
      saveCfg(cfg, $('#remember').checked);
      start();
    }).catch(function (e) {
      showLogin(e.status === 401 ? '權杖無效或已過期。' : e.status === 404 ? '找不到儲存庫，或權杖沒有這個儲存庫的權限。' : e.message);
    });
  });
  $('#local-mode').addEventListener('click', function () { state.cfg = { token: '', owner: '', repo: '', branch: '' }; start(); });
  $('#btn-logout').addEventListener('click', function () {
    if (dirty() && !confirm('還有沒發布的修改，確定要登出？（修改會保留在這台電腦的草稿）')) return;
    try { sessionStorage.removeItem('hs-admin'); localStorage.removeItem('hs-admin'); } catch (e) { /* ignore */ }
    location.reload();
  });

  function start() {
    $('#login').hidden = true; $('#app').hidden = false;
    $('#btn-download').hidden = !!state.cfg.token;
    $('#btn-save').hidden = !state.cfg.token;
    setStatus('載入中…');
    Promise.all(KEYS.map(function (k) { return readFile(FILES[k]); })).then(function (res) {
      KEYS.forEach(function (k, i) { state.data[k] = JSON.parse(res[i].text); state.sha[k] = res[i].sha; state.saved[k] = text(k); });
      restoreDraft();
      buildNav(); renderSection(); updateDirty();
      setStatus(state.cfg.token ? '已載入 ' + state.cfg.owner + '/' + state.cfg.repo + '@' + state.cfg.branch : '本機模式：可以編輯與下載 JSON，不能發布');
    }).catch(function (e) {
      if (e.status === 401) { showLogin('權杖無效或已過期，請重新登入。'); return; }
      setStatus('載入失敗：' + e.message, 'error');
    });
  }

  /* ================= 草稿與修改狀態 ================= */
  // 要寫進檔案的內容；消息裡沒填的選項不寫進去，只是打開來看也就不會變成「有修改」
  function textOf(k, d) {
    if (k === 'news') d = d.map(function (n) {
      var o = Object.assign({}, n);
      ['text', 'items'].forEach(function (f) { if (o[f] && !o[f].zh.length && !o[f].en.length) delete o[f]; });
      return o;
    });
    return json(d);
  }
  function text(k) { return textOf(k, state.data[k]); }
  function changed(k) { return text(k) !== state.saved[k]; }
  function dirty() {
    return KEYS.some(changed) || Object.keys(state.images).length > 0;
  }
  var draftTimer = null;
  function updateDirty() {
    var d = dirty();
    $('#btn-save').disabled = !d; $('#btn-discard').disabled = !d;
    document.title = (d ? '● ' : '') + '內容後台｜HACHIMAN STUDIO';
    clearTimeout(draftTimer);
    draftTimer = setTimeout(function () {
      try {
        if (d) localStorage.setItem(DRAFT_KEY, JSON.stringify({ data: state.data, base: state.saved, at: Date.now() }));
        else localStorage.removeItem(DRAFT_KEY);
      } catch (e) { /* 草稿只是方便用，存不了就算了 */ }
    }, 400);
  }
  function restoreDraft() {
    var d = null;
    try { d = JSON.parse(localStorage.getItem(DRAFT_KEY) || 'null'); } catch (e) { d = null; }
    if (!d || !d.data || !KEYS.every(function (k) { return d.data[k]; })) return;
    // 只套回草稿裡改過的檔案。沒改過的用剛載入的版本，別處新寫的消息才不會被舊草稿蓋回去
    var base = d.base || {};
    var mine = KEYS.filter(function (k) { var t = textOf(k, d.data[k]); return t !== base[k] && t !== state.saved[k]; });
    if (!mine.length) return;
    var both = mine.filter(function (k) { return base[k] !== state.saved[k]; });
    var when = new Date(d.at).toLocaleString('zh-TW');
    var msg = '找到 ' + when + ' 還沒發布的草稿。要繼續編輯這份草稿嗎？' +
      (both.length ? '\n\n⚠ ' + both.map(function (k) { return FILES[k]; }).join('、') + ' 在那之後也有更新，套用草稿會蓋掉那些更新。' : '') +
      '\n（上傳的圖片不會保存在草稿裡，需要重新上傳。）';
    if (confirm(msg)) mine.forEach(function (k) { state.data[k] = d.data[k]; });
    else { try { localStorage.removeItem(DRAFT_KEY); } catch (e) { /* ignore */ } }
  }
  window.addEventListener('beforeunload', function (e) { if (state.data.site && dirty()) { e.preventDefault(); e.returnValue = ''; } });
  $('#btn-discard').addEventListener('click', function () {
    if (!confirm('放棄所有還沒發布的修改？')) return;
    KEYS.forEach(function (k) { state.data[k] = JSON.parse(state.saved[k]); });
    state.item = null;
    Object.keys(state.images).forEach(function (p) { URL.revokeObjectURL(state.images[p].url); });
    state.images = {};
    renderSection(); updateDirty();
  });
  $('#btn-download').addEventListener('click', function () {
    KEYS.forEach(function (k) {
      var a = h('a', { href: URL.createObjectURL(new Blob([text(k)], { type: 'application/json' })), download: k + '.json' });
      document.body.appendChild(a); a.click(); a.remove();
    });
  });

  /* ================= 欄位元件 ================= */
  // 每個欄位都直接修改傳進來的物件 obj[key]，改完呼叫 updateDirty()
  var HTML_HINT = '可用 <strong>粗體</strong>、<em>強調</em>、<br> 換行、<a href="…">連結</a>';

  function field(label, input, hint) {
    return h('div', { class: 'field' }, h('label', { class: 'field-label' }, label), input, hint ? h('p', { class: 'hint', text: hint }) : null);
  }
  function textInput(obj, key, o) {
    o = o || {};
    var el = h(o.multiline ? 'textarea' : 'input', { placeholder: o.placeholder || '', rows: o.multiline ? (o.rows || 3) : null, type: o.type || null, class: o.code ? 'code' : null });
    if (o.code) el.spellcheck = false;
    el.value = obj[key] == null ? '' : obj[key];
    el.addEventListener('input', function () { obj[key] = el.value; if (o.onInput) o.onInput(el.value); updateDirty(); });
    if (o.multiline) autoGrow(el);
    return el;
  }
  function autoGrow(el) {
    var fit = function () { el.style.height = 'auto'; el.style.height = Math.min(el.scrollHeight + 2, 420) + 'px'; };
    el.addEventListener('input', fit); requestAnimationFrame(fit);
  }
  function biInput(obj, key, o) {
    o = o || {};
    if (!obj[key] || typeof obj[key] !== 'object') obj[key] = bi(obj[key]);
    var v = obj[key];
    var en;
    var mark = function () { en.classList.toggle('missing', !v.en && !!v.zh); };
    var zh = textInput(v, 'zh', { multiline: o.multiline, rows: o.rows, onInput: mark });
    en = textInput(v, 'en', { multiline: o.multiline, rows: o.rows, placeholder: 'English（空白時英文版顯示中文）', onInput: mark });
    mark();
    return h('div', { class: 'bi' }, h('div', null, h('span', { class: 'lang', text: '中文' }), zh), h('div', null, h('span', { class: 'lang', text: 'EN' }), en));
  }
  function select(obj, key, options, onChange) {
    var el = h('select', null, options.map(function (op) { return h('option', { value: op[0], text: op[1] }); }));
    el.value = obj[key];
    if (el.value !== obj[key] && obj[key]) { el.appendChild(h('option', { value: obj[key], text: obj[key] + '（未定義）' })); el.value = obj[key]; }
    el.addEventListener('change', function () { obj[key] = el.value; if (onChange) onChange(el.value); updateDirty(); });
    return el;
  }
  function checkbox(obj, key, label, onChange) {
    var el = h('input', { type: 'checkbox' }); el.checked = !!obj[key];
    el.addEventListener('change', function () { obj[key] = el.checked; if (onChange) onChange(el.checked); updateDirty(); });
    return h('label', { class: 'check' }, el, ' ' + label);
  }
  function stringList(arr, o) {
    // 簡單的字串清單（例如研究標籤）：一行一個
    o = o || {};
    var el = h('textarea', { rows: 3, placeholder: o.placeholder || '一行一個' });
    el.value = arr.join('\n');
    el.addEventListener('input', function () {
      var lines = el.value.split('\n').map(function (s) { return s.trim(); }).filter(Boolean);
      arr.length = 0; Array.prototype.push.apply(arr, lines); updateDirty();
    });
    autoGrow(el);
    return el;
  }
  function biLines(obj, key, o) {
    // { zh: [..], en: [..] }：兩欄，一行一項
    o = o || {};
    if (!obj[key]) obj[key] = { zh: [], en: [] };
    var v = obj[key];
    var col = function (lang, ph) {
      var el = h('textarea', { rows: 4, placeholder: ph }); el.value = (v[lang] || []).join('\n');
      el.addEventListener('input', function () { v[lang] = el.value.split('\n').map(function (s) { return s.trim(); }).filter(Boolean); updateDirty(); });
      autoGrow(el);
      return h('div', null, h('span', { class: 'lang', text: lang === 'zh' ? '中文' : 'EN' }), el);
    };
    return h('div', { class: 'bi' }, col('zh', '一行一項'), col('en', o.enPlaceholder || 'English, one per line（空白時顯示中文）'));
  }

  // 可新增、刪除、排序的清單；renderItem(item, index) 回傳內容
  function list(arr, o) {
    var wrap = h('div', { class: 'list' });
    function draw() {
      wrap.innerHTML = '';
      arr.forEach(function (item, i) {
        var tools = h('div', { class: 'item-tools' },
          h('span', { class: 'item-title', text: o.title ? o.title(item, i) : '#' + (i + 1) }),
          h('button', { type: 'button', class: 'icon-btn', title: '上移', 'aria-label': '上移', disabled: i === 0, onclick: function () { move(i, -1); } }, '↑'),
          h('button', { type: 'button', class: 'icon-btn', title: '下移', 'aria-label': '下移', disabled: i === arr.length - 1, onclick: function () { move(i, 1); } }, '↓'),
          h('button', { type: 'button', class: 'icon-btn danger', title: '刪除', 'aria-label': '刪除', onclick: function () {
            if (o.confirmDelete === false || confirm('刪除「' + (o.title ? o.title(item, i) : '#' + (i + 1)) + '」？')) { arr.splice(i, 1); updateDirty(); draw(); }
          } }, '✕'));
        wrap.appendChild(h('div', { class: 'item' }, tools, o.render(item, i)));
      });
      wrap.appendChild(h('button', { type: 'button', class: 'btn add', onclick: function () { arr.push(o.make()); updateDirty(); draw(); } }, '＋ ' + (o.addLabel || '新增一項')));
    }
    function move(i, d) { var x = arr.splice(i, 1)[0]; arr.splice(i + d, 0, x); updateDirty(); draw(); }
    draw();
    return wrap;
  }
  function group(title, children, note) {
    return h('section', { class: 'group' }, h('h2', { text: title }), note ? h('p', { class: 'hint', text: note }) : null, children);
  }

  /* ---------- 圖片：在瀏覽器裡縮小並轉成 WebP 再上傳 ---------- */
  function toWebp(file) {
    return createImageBitmap(file).then(function (bmp) {
      var scale = Math.min(1, MAX_IMG / bmp.width);
      var c = document.createElement('canvas');
      c.width = Math.round(bmp.width * scale); c.height = Math.round(bmp.height * scale);
      c.getContext('2d').drawImage(bmp, 0, 0, c.width, c.height);
      return new Promise(function (res, rej) { c.toBlob(function (b) { b ? res(b) : rej(new Error('圖片轉換失敗')); }, 'image/webp', IMG_QUALITY); });
    });
  }
  function slug(s) { return String(s || 'image').toLowerCase().replace(/[^a-z0-9-]+/g, '-').replace(/^-+|-+$/g, '') || 'image'; }
  function pickImage(prefix, cb, dir) {
    var inp = h('input', { type: 'file', accept: 'image/*' });
    inp.addEventListener('change', function () {
      var f = inp.files[0]; if (!f) return;
      setStatus('處理圖片中…');
      toWebp(f).then(function (blob) {
        var path = 'assets/img/' + (dir || 'works') + '/' + slug(prefix) + '-' + Date.now().toString(36) + '.webp';
        state.images[path] = { blob: blob, url: URL.createObjectURL(blob) };
        setStatus('圖片已轉成 WebP：' + kb(f.size) + ' → ' + kb(blob.size) + '（發布時上傳）', 'ok');
        cb(path);
      }).catch(function (e) { setStatus('圖片處理失敗：' + e.message, 'error'); });
    });
    inp.click();
  }
  function forgetImage(path) {
    if (state.images[path]) { URL.revokeObjectURL(state.images[path].url); delete state.images[path]; }
  }
  function imageField(obj, key, prefix, dir) {
    var wrap = h('div', { class: 'image-field' });
    function draw() {
      wrap.innerHTML = '';
      var path = obj[key] || '';
      var pathInput = textInput(obj, key, { placeholder: 'assets/img/' + (dir || 'works') + '/…', code: true, onInput: function () { img.src = imgSrc(obj[key]); } });
      var img = h('img', { src: path ? imgSrc(path) : '', alt: '', loading: 'lazy' });
      wrap.append(h('div', { class: 'thumb' }, img), h('div', { class: 'image-meta' }, pathInput,
        h('button', { type: 'button', class: 'btn', onclick: function () { pickImage(prefix(), function (p) { forgetImage(obj[key]); obj[key] = p; updateDirty(); draw(); }, dir); } }, '上傳新圖片')));
    }
    draw();
    return wrap;
  }
  function gallery(arr, prefix) {
    var wrap = h('div', { class: 'gallery' });
    function draw() {
      wrap.innerHTML = '';
      arr.forEach(function (p, i) {
        wrap.appendChild(h('figure', null, h('img', { src: imgSrc(p), alt: '', loading: 'lazy' }),
          h('figcaption', null,
            h('button', { type: 'button', class: 'icon-btn', 'aria-label': '往前', disabled: i === 0, onclick: function () { arr.splice(i - 1, 0, arr.splice(i, 1)[0]); updateDirty(); draw(); } }, '←'),
            h('button', { type: 'button', class: 'icon-btn', 'aria-label': '往後', disabled: i === arr.length - 1, onclick: function () { arr.splice(i + 1, 0, arr.splice(i, 1)[0]); updateDirty(); draw(); } }, '→'),
            h('button', { type: 'button', class: 'icon-btn danger', 'aria-label': '移除', onclick: function () { forgetImage(arr[i]); arr.splice(i, 1); updateDirty(); draw(); } }, '✕'))));
      });
      wrap.appendChild(h('button', { type: 'button', class: 'btn add', onclick: function () { pickImage(prefix(), function (p) { arr.push(p); updateDirty(); draw(); }); } }, '＋ 加一張畫面'));
    }
    draw();
    return wrap;
  }

  /* ================= 各區塊 ================= */
  function ttl(item, k) { var v = item[k]; return (v && (v.zh || v.en)) || '（未命名）'; }
  function pair(a, b, labels, addLabel) {
    // 「標題＋內文」這種最常見的清單
    return { title: function (x) { return ttl(x, a); }, addLabel: addLabel || '新增一項',
      make: function () { var o = {}; o[a] = bi(); o[b] = bi(); return o; },
      render: function (x) { return [field(labels[0], biInput(x, a)), field(labels[1], biInput(x, b, { multiline: true }), HTML_HINT)]; } };
  }
  var PAGE_NAMES = { index: '首頁', games: '遊戲庫', news: '最新消息', services: '接案服務', works: '作品案例', about: '關於', growth: '成長時間線', contact: '聯絡', privacy: '隱私權政策', notfound: '找不到頁面' };

  var SECTIONS = [
    { id: 'news', label: '消息與更新', file: 'news', render: renderNews },
    { id: 'games', label: '遊戲', file: 'games', render: renderGames },
    { id: 'works', label: '作品', file: 'works', render: renderWorks },
    { id: 'home', label: '首頁', keys: ['hero', 'home_services', 'featured', 'home_about'], render: function (s) {
      return [
        group('開場', [
          field('大標題', biInput(s.hero, 'title', { multiline: true, rows: 2 }), HTML_HINT),
          field('介紹', biInput(s.hero, 'lead', { multiline: true }), HTML_HINT),
          field('主要按鈕', biInput(s.hero, 'cta_games')),
          field('次要按鈕', biInput(s.hero, 'cta_services'))
        ], '下面的遊戲圖牆和最新消息會自動帶出「遊戲」和「消息與更新」的內容；圖牆最大的那一格是勾了「首頁大圖」的遊戲。'),
        group('接案服務', [field('標題', biInput(s.home_services, 'heading')), field('內文', biInput(s.home_services, 'text', { multiline: true }), HTML_HINT)], '右邊的清單來自「接案服務」。'),
        group('作品案例', [field('說明', biInput(s.featured, 'intro', { multiline: true }), HTML_HINT)], '要哪些作品出現在首頁，請到「作品」勾選「放在首頁」；最多顯示前 4 件。'),
        group('工作室', [field('標題', biInput(s.home_about, 'heading')), field('內文', biInput(s.home_about, 'text', { multiline: true }), HTML_HINT)])
      ];
    } },
    { id: 'services', label: '接案服務', keys: ['services'], render: function (s) {
      var c = s.services;
      return [
        group('頁首', [field('標題', biInput(c, 'heading')), field('說明', biInput(c, 'intro', { multiline: true }), HTML_HINT)]),
        group('服務項目', list(c.items, { title: function (x) { return ttl(x, 'title'); }, addLabel: '新增服務',
          make: function () { return { id: 'service-' + Date.now().toString(36), title: bi(), short: bi(), text: bi(), does: { zh: [], en: [] }, examples: [] }; },
          render: function (x) {
            return [field('名稱', biInput(x, 'title')), field('首頁上的一句話', biInput(x, 'short')), field('說明', biInput(x, 'text', { multiline: true }), HTML_HINT),
              field('做得到的事（一行一項）', biLines(x, 'does')),
              field('做過的例子（一行一個作品或遊戲的代號）', stringList(x.examples)),
              field('代號（網址會用到，英文小寫）', textInput(x, 'id', { code: true }))];
          } }), '例子會標出來源（自主開發、任職單位內部工具…），不要放沒有真的做過的東西。'),
        group('合作怎麼進行', [field('標題', biInput(c.process, 'heading')), field('說明', biInput(c.process, 'intro')),
          list(c.process.steps, pair('title', 'text', ['步驟', '內文'], '新增步驟'))]),
        group('來信前先知道', [field('標題', biInput(c.scope, 'heading')), list(c.scope.items, pair('title', 'text', ['標題', '內文']))]),
        group('常見問題', [field('標題', biInput(c.faq, 'heading')), list(c.faq.items, pair('q', 'a', ['問題', '回答'], '新增問題'))])
      ];
    } },
    { id: 'about', label: '關於', keys: ['about', 'cats', 'founder'], render: function (s) {
      var f = s.founder, c = s.cats;
      var rows = function (a, b, labels, add) { var o = pair(a, b, labels, add); return o; };
      return [
        group('頁首', [field('標題', biInput(s.about, 'heading')), field('說明', biInput(s.about, 'intro', { multiline: true }), HTML_HINT)]),
        group('工作室資料', [field('標題', biInput(s.about, 'company_heading')), list(s.about.company, rows('k', 'v', ['項目', '內容'], '新增一列'))], '最後一列「聯絡」會自動帶出「網站設定」的 Email。'),
        group('兩隻貓', [
          field('標題', biInput(c, 'heading')), field('說明', biInput(c, 'intro', { multiline: true }), HTML_HINT),
          c.cards.map(function (x, i) {
            return h('div', { class: 'item' }, h('div', { class: 'item-tools' }, h('span', { class: 'item-title', text: i ? '歐雷' : '八萬' })),
              field('個性標籤', biInput(x, 'tag')), field('名字', biInput(x, 'name')), field('介紹', biInput(x, 'text', { multiline: true }), HTML_HINT),
              field('圖片替代文字', biInput(x, 'alt')));
          })
        ]),
        group('負責人', [field('標題', biInput(f, 'heading')), field('自我介紹', biInput(f, 'text', { multiline: true }), HTML_HINT)]),
        group('經歷', [field('標題', biInput(f, 'experience_title')), list(f.experience, rows('name', 'note', ['產業・部門', '期間與內容'], '新增經歷'))], '只寫產業與部門，不寫公司名稱與職稱。'),
        group('學歷', [field('標題', biInput(f, 'education_title')), list(f.education, rows('name', 'note', ['學校與科系', '說明'], '新增學歷'))]),
        group('技能', [field('標題', biInput(f, 'skills_title')), list(f.skills, rows('label', 'text', ['類別', '內容'], '新增技能類別'))]),
        group('研究領域', [
          field('標題', biInput(f, 'research_title')),
          field('段落', list(f.research, { title: function (x, i) { return '第 ' + (i + 1) + ' 段'; }, addLabel: '新增段落',
            make: function () { return bi(); }, render: function (x, i) { return biInput(f.research, i, { multiline: true }); } }), HTML_HINT)
        ])
      ];
    } },
    { id: 'contact', label: '聯絡', keys: ['contact'], render: function (s) {
      var c = s.contact;
      return [
        group('頁首', [field('區塊標題（首頁、關於頁的最下面）', biInput(c, 'heading')), field('聯絡頁的說明', biInput(c, 'intro', { multiline: true }), HTML_HINT)], 'Email、Discord、Threads 的網址在「網站設定」。'),
        group('想委託的人', [field('標題', biInput(c.project, 'title')), field('內文', biInput(c.project, 'text', { multiline: true }), HTML_HINT)]),
        group('玩家', [field('標題', biInput(c.players, 'title')), field('內文', biInput(c.players, 'text', { multiline: true }), HTML_HINT)]),
        group('來信可以寫這些', [field('標題', biInput(c, 'tips_heading')), list(c.tips, pair('title', 'text', ['標題', '內文']))])
      ];
    } },
    { id: 'lists', label: '遊戲庫頁・消息頁', keys: ['games_page', 'news_page'], render: function (s) {
      return [
        group('遊戲庫頁', [field('標題', biInput(s.games_page, 'heading')), field('說明', biInput(s.games_page, 'intro', { multiline: true }), HTML_HINT),
          s.games_page.stages.map(function (x) { return field('「' + label(STAGES, x.key) + '」的意思', biInput(x, 'text')); })]),
        group('最新消息頁', [field('標題', biInput(s.news_page, 'heading')), field('說明', biInput(s.news_page, 'intro', { multiline: true }), HTML_HINT)])
      ];
    } },
    { id: 'works-page', label: '作品案例頁', keys: ['works_page', 'categories', 'statuses'], render: function (s) {
      var w = s.works_page;
      return [
        group('作品案例頁', [field('標題', biInput(w, 'heading')), field('說明', biInput(w, 'intro', { multiline: true }), HTML_HINT), field('頁尾附註', biInput(w, 'footnote', { multiline: true }), HTML_HINT)]),
        group('作品類別', list(s.categories, { title: function (x) { return ttl(x, 'label') + '（' + x.key + '）'; }, addLabel: '新增類別',
          make: function () { return { key: 'new-' + Date.now().toString(36), label: bi() }; },
          render: function (x) { return [field('代號（英文小寫，作品用它分類）', textInput(x, 'key', { code: true })), field('名稱', biInput(x, 'label'))]; } }),
          '順序就是篩選按鈕的順序。'),
        group('作品狀態', list(s.statuses, { title: function (x) { return ttl(x, 'label'); }, addLabel: '新增狀態',
          make: function () { return { key: '新狀態', label: bi() }; },
          render: function (x) { return [field('代號（作品用它選狀態，通常和中文名稱相同）', textInput(x, 'key')), field('名稱', biInput(x, 'label'))]; } }))
      ];
    } },
    { id: 'growth', label: '成長時間線', keys: ['growth_page'], render: function (s) {
      var g = s.growth_page;
      return [
        group('頁面文字', [field('標題', biInput(g, 'heading')), field('說明', biInput(g, 'intro', { multiline: true }), HTML_HINT), field('最底下的結尾句', biInput(g, 'end_text'))]),
        group('年度標題', list(g.eras, { title: function (x) { return x.year + '・' + ttl(x, 'title'); }, addLabel: '新增年度',
          make: function () { return { year: String(new Date().getFullYear()), title: bi(), text: bi() }; },
          render: function (x) { return [field('年份', textInput(x, 'year')), field('標題', biInput(x, 'title')), field('說明', biInput(x, 'text', { multiline: true }))]; } }),
          '時間線上每一年開頭的標題；遊戲和作品依日期自動排進對應的年份。'),
        group('里程碑', list(g.milestones, { title: function (x) { return x.date + '・' + ttl(x, 'title'); }, addLabel: '新增里程碑',
          make: function () { return { date: new Date().toISOString().slice(0, 7), title: bi(), text: bi() }; },
          render: function (x) { return [field('年月', textInput(x, 'date', { type: 'month' })), field('標題', biInput(x, 'title')), field('說明', biInput(x, 'text', { multiline: true }))]; } }),
          '不是遊戲或作品、但想放進時間線的事，例如工作室成立。')
      ];
    } },
    { id: 'settings', label: '網站設定', keys: ['settings', 'pages', 'tagline'], render: function (s) {
      return [
        group('聯絡與社群', [
          field('公開 Email（留空就隱藏寄信按鈕）', textInput(s.settings, 'email', { type: 'email', code: true })),
          field('Discord 邀請連結', textInput(s.settings, 'discord', { code: true })),
          field('Threads', textInput(s.settings, 'threads', { code: true })),
          field('itch.io', textInput(s.settings, 'itch', { code: true })),
          field('LINE 貼圖', textInput(s.settings, 'line_stickers', { code: true })),
          field('贊助頁（留空就不顯示贊助按鈕）', textInput(s.settings, 'support', { code: true })),
          field('點擊數／留言後端網址（留空就不顯示）', textInput(s.settings, 'social_api', { code: true })),
          field('GitHub', textInput(s.settings, 'github', { code: true })),
          field('頁尾標語', biInput(s, 'tagline'))
        ], '留空的社群連結不會出現在頁尾。'),
        group('統計與廣告', [
          field('GoatCounter 代碼（留空不統計）', textInput(s.settings, 'goatcounter', { code: true })),
          field('AdSense 發布商 ID（ca-pub- 加 16 位數字；留空表示沒有）', textInput(s.settings, 'adsense', { code: true }))
        ], 'AdSense 給子網域上的遊戲用。填了之後，網站會加上驗證標記並產生 ads.txt；網站本身不放廣告。'),
        group('搜尋引擎與分享預覽', Object.keys(s.pages).map(function (k) {
          return h('div', { class: 'item' }, h('div', { class: 'item-tools' }, h('span', { class: 'item-title', text: PAGE_NAMES[k] || k })),
            field('標題', biInput(s.pages[k], 'title')), field('描述', biInput(s.pages[k], 'description', { multiline: true })));
        }), '顯示在瀏覽器分頁、Google 搜尋結果與 LINE／Facebook 的分享預覽。')
      ];
    } }
  ];

  function label(options, key) { return (options.filter(function (o) { return o[0] === key; })[0] || [key, key])[1]; }
  function today() { var d = new Date(); return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); }
  function open(i) { state.item = i; renderSection(); window.scrollTo(0, 0); }
  function linkList(arr, make) {
    return list(arr, { title: function (x) { return x.label.zh || x.href || '連結'; }, addLabel: '新增連結',
      make: function () { return { label: clone(make), href: '' }; },
      render: function (x) { return [field('按鈕文字', biInput(x, 'label')), field('網址', textInput(x, 'href', { code: true }))]; } });
  }

  /* ---------- 消息與更新：寫一次，同時出現在最新消息頁、首頁和那款遊戲的介紹頁 ---------- */
  var NEWS_TYPES = [['update', '更新（改了哪些東西）'], ['release', '上線（新遊戲、新版本上架）'], ['notice', '公告（活動、維護、其他）']];
  function gameName(id) {
    if (!id) return '工作室';
    var g = state.data.games.filter(function (x) { return x.id === id; })[0];
    return g ? g.short.zh || g.id : id + '（找不到這款遊戲）';
  }
  function renderNews() {
    var news = state.data.news;
    if (state.item != null && news[state.item]) return renderNewsItem(news[state.item], state.item);
    state.item = null;
    var order = news.map(function (n, i) { return i; }).sort(function (a, b) { return news[a].date < news[b].date ? 1 : news[a].date > news[b].date ? -1 : a - b; });
    return [group('消息與更新（' + news.length + '）', [
      h('div', { class: 'row' }, h('button', { type: 'button', class: 'btn primary', onclick: function () {
        news.unshift({ id: 'news-' + today().replace(/-/g, '') + '-' + Date.now().toString(36).slice(-3), date: today(), type: 'update', title: bi(), items: { zh: [], en: [] } });
        updateDirty(); open(0);
      } }, '＋ 寫一則')),
      h('div', { class: 'rows' }, order.map(function (i) {
        var n = news[i];
        return h('button', { type: 'button', class: 'row-open', onclick: function () { open(i); } },
          h('span', { class: 'row-date', text: n.date }), h('span', { class: 'row-kind', text: label(NEWS_TYPES, n.type).slice(0, 2) + '・' + gameName(n.game) }), h('strong', { text: ttl(n, 'title') }));
      }))
    ], '遊戲只要有更新、上線、上架或公告，就在這裡寫一則。會同時出現在最新消息頁、首頁和那款遊戲的介紹頁。')];
  }
  function renderNewsItem(n, idx) {
    var games = [['', '工作室（不屬於某一款遊戲）']].concat(state.data.games.map(function (g) { return [g.id, g.short.zh || g.id]; }));
    var pickGame = select({ game: n.game || '' }, 'game', games, function (v) { if (v) n.game = v; else delete n.game; });
    return [
      h('div', { class: 'row' },
        h('button', { type: 'button', class: 'btn', onclick: function () { open(null); } }, '← 所有消息'),
        h('button', { type: 'button', class: 'btn danger', onclick: function () {
          if (!confirm('刪除「' + ttl(n, 'title') + '」？')) return;
          state.data.news.splice(idx, 1); updateDirty(); open(null);
        } }, '刪除這一則')),
      h('section', { class: 'group' }, h('h2', { text: '消息' }),
        h('div', { class: 'grid3' }, field('日期', textInput(n, 'date', { type: 'date' })), field('哪一款遊戲', pickGame), field('種類', select(n, 'type', NEWS_TYPES))),
        field('標題', biInput(n, 'title')),
        field('更新項目（一行一項，沒有就留空）', biLines(n, 'items'), '寫玩家看得懂、感覺得到的改變，不用寫程式細節。'),
        field('內文（選填）', biInput(n, 'text', { multiline: true }), HTML_HINT),
        checkbox({ on: !!n.link }, 'on', '加一個連結', function (on) { if (on) n.link = { label: bi(), href: '' }; else delete n.link; renderSection(); }),
        n.link ? h('div', { class: 'item' }, field('連結文字', biInput(n.link, 'label')), field('網址', textInput(n.link, 'href', { code: true }))) : null,
        field('代號（這一則的網址會用到，發布後不要改）', textInput(n, 'id', { code: true })))
    ];
  }

  /* ---------- 遊戲 ---------- */
  var STAGES = [['full', '正式'], ['demo', '試玩'], ['dev', '試做（還不能玩）']];
  var MODES = [['single', '單機'], ['online', '線上']];
  function renderGames() {
    var games = state.data.games;
    if (state.item != null && games[state.item]) return renderGame(games[state.item], state.item);
    state.item = null;
    var grid = h('div', { class: 'work-grid' });
    (function draw() {
      grid.innerHTML = '';
      games.forEach(function (g, i) {
        grid.appendChild(h('div', { class: 'work-card' + (g.hidden ? ' is-hidden' : '') },
          h('button', { type: 'button', class: 'work-open', onclick: function () { open(i); } },
            h('img', { src: g.cover ? imgSrc(g.cover) : '', alt: '', loading: 'lazy' }),
            h('span', { class: 'work-name', text: ttl(g, 'title') }),
            h('span', { class: 'work-meta', text: label(STAGES, g.stage).slice(0, 2) + '・' + label(MODES, g.mode) + (g.featured ? '・首頁大圖' : '') + (g.hidden ? '・已隱藏' : '') })),
          h('div', { class: 'work-order' },
            h('button', { type: 'button', class: 'icon-btn', 'aria-label': '往前', disabled: i === 0, onclick: function () { games.splice(i - 1, 0, games.splice(i, 1)[0]); updateDirty(); draw(); } }, '←'),
            h('button', { type: 'button', class: 'icon-btn', 'aria-label': '往後', disabled: i === games.length - 1, onclick: function () { games.splice(i + 1, 0, games.splice(i, 1)[0]); updateDirty(); draw(); } }, '→'))));
      });
    })();
    return [group('遊戲（' + games.length + '）', [
      h('div', { class: 'row' }, h('button', { type: 'button', class: 'btn primary', onclick: function () {
        games.push({ id: 'new-game-' + Date.now().toString(36), title: bi(), short: bi(), stage: 'dev', mode: 'single', genre: bi(), tagline: bi(), description: bi(), players: bi(), platforms: bi('網頁（電腦、手機）', 'Web (computer and phone)'),
          languages: bi('繁體中文', 'Traditional Chinese'), price: bi('免費', 'Free'), date: today().slice(0, 7), hidden: true, cover: '', tone: { bg: '#3b312a', ink: '#ffffff' }, play: [], links: [], facts: [], shots: [] });
        updateDirty(); open(games.length - 1);
      } }, '＋ 新增遊戲')),
      grid
    ], '這裡的順序就是遊戲庫和頁尾的順序。還沒公開的遊戲不要放進來：這個儲存庫是公開的，「隱藏」只是不顯示在網站上，別人還是看得到檔案。')];
  }
  function renderGame(g, idx) {
    var prefix = function () { return g.id; };
    ['play', 'links', 'facts', 'shots'].forEach(function (k) { if (!g[k]) g[k] = []; });
    if (!g.tone) g.tone = { bg: '#3b312a', ink: '#ffffff' };
    if (!g.cover_alt) g.cover_alt = bi();
    return [
      h('div', { class: 'row' },
        h('button', { type: 'button', class: 'btn', onclick: function () { open(null); } }, '← 所有遊戲'),
        h('a', { class: 'btn link', href: '../games/' + encodeURIComponent(g.id) + '.html', target: '_blank', rel: 'noopener' }, '在網站上看（已發布的版本）'),
        h('button', { type: 'button', class: 'btn danger', onclick: function () {
          if (state.data.news.some(function (n) { return n.game === g.id; })) { alert('這款遊戲還有消息，不能刪除。可以改成「隱藏」，或先刪掉它的消息。'); return; }
          if (!confirm('刪除「' + ttl(g, 'title') + '」？（圖片和介紹內文的檔案不會刪除）')) return;
          state.data.games.splice(idx, 1); updateDirty(); open(null);
        } }, '刪除遊戲')),
      group(ttl(g, 'title'), [
        h('div', { class: 'grid3' }, field('狀態', select(g, 'stage', STAGES)), field('遊玩方式', select(g, 'mode', MODES)),
          field('顯示', h('div', { class: 'checks' }, checkbox(g, 'featured', '首頁大圖'), checkbox(g, 'hidden', '隱藏')))),
        field('完整名稱', biInput(g, 'title')),
        field('簡稱（首頁、頁尾、消息用）', biInput(g, 'short')),
        field('一句話介紹', biInput(g, 'tagline')),
        field('類型', biInput(g, 'genre')),
        field('搜尋結果與分享預覽的描述', biInput(g, 'description', { multiline: true })),
        h('div', { class: 'grid2' }, field('代號（介紹頁的網址，發布後不要改）', textInput(g, 'id', { code: true })), field('公開年月（時間線排序用）', textInput(g, 'date', { type: 'month' })))
      ], '介紹頁的內文在儲存庫的 content/games/' + g.id + '.zh.html 和 .en.html；沒有檔案時，介紹頁會先顯示上面的描述。'),
      group('遊玩連結', linkList(g.play, bi('開始玩', 'Play')), '第一個是主要按鈕，也是遊戲庫「開始玩」連去的地方。「試做」不能放遊玩連結，「試玩」和「正式」一定要有。'),
      group('基本資料', [
        field('人數（沒有就留空）', biInput(g, 'players')), field('平台', biInput(g, 'platforms')), field('語言', biInput(g, 'languages')), field('價格', biInput(g, 'price')),
        field('其他資料', list(g.facts, pair('k', 'v', ['項目', '內容'], '新增一列'))),
        field('其他連結', linkList(g.links, bi()))
      ]),
      group('圖片', [
        field('主圖（16:9）', imageField(g, 'cover', prefix, 'games'), '上傳的圖片會自動縮到 ' + MAX_IMG + 'px 寬並轉成 WebP。'),
        field('主圖在畫什麼（給看不到圖的人；換圖時一起改）', biInput(g, 'cover_alt')),
        field('分享預覽圖（1200×630 的 JPG；留空就用主圖）', textInput(g, 'og_image', { code: true })),
        field('遊戲畫面', list(g.shots, { title: function (x, i) { return '畫面 ' + (i + 1); }, addLabel: '新增畫面', make: function () { return { src: '', alt: bi() }; },
          render: function (x) { return [imageField(x, 'src', prefix, 'games'), field('這張圖在畫什麼（給看不到圖的人）', biInput(x, 'alt')), field('英文頁改用這張圖（選填，圖片的路徑）', textInput(x, 'src_en', { code: true }))]; } })),
        h('div', { class: 'grid2' }, field('介紹頁頂端的底色', textInput(g.tone, 'bg', { type: 'color' })), field('底色上的文字顏色', textInput(g.tone, 'ink', { type: 'color' })))
      ])
    ];
  }

  /* ---------- 作品 ---------- */
  var ACCESS = [['live', '可實際使用（公開上線）'], ['demo', '線上示範（原本介面＋虛構資料）'], ['none', '僅介紹']];
  var ORIGINS = [['own', '自主開發'], ['partner', '與夥伴合作'], ['workplace', '任職單位內部工具'], ['course', '課程專案']];
  function newWork() {
    return { id: 'new-work-' + Date.now().toString(36), title: bi(), date: new Date().toISOString().slice(0, 7), year: String(new Date().getFullYear()),
      category: (state.data.site.categories[0] || {}).key || 'product', status: (state.data.site.statuses[0] || {}).key || '', access: 'none', origin: 'own',
      featured: false, hidden: true, cover: '', gallery: [], summary: bi(), role: bi(), growth: bi(), note: bi(),
      highlights: { zh: [], en: [] }, stack: { zh: [], en: [] }, links: [] };
  }
  function renderWorks() {
    var works = state.data.works;
    if (state.item != null && works[state.item]) return renderWork(works[state.item], state.item);
    state.item = null;
    var grid = h('div', { class: 'work-grid' });
    function draw() {
      grid.innerHTML = '';
      works.forEach(function (w, i) {
        grid.appendChild(h('div', { class: 'work-card' + (w.hidden ? ' is-hidden' : '') },
          h('button', { type: 'button', class: 'work-open', onclick: function () { open(i); } },
            h('img', { src: w.cover ? imgSrc(w.cover) : '', alt: '', loading: 'lazy' }),
            h('span', { class: 'work-name', text: w.title.zh || w.id }),
            h('span', { class: 'work-meta', text: w.date + (w.featured ? '・首頁' : '') + (w.hidden ? '・已隱藏' : '') })),
          h('div', { class: 'work-order' },
            h('button', { type: 'button', class: 'icon-btn', 'aria-label': '往前', disabled: i === 0, onclick: function () { works.splice(i - 1, 0, works.splice(i, 1)[0]); updateDirty(); draw(); } }, '←'),
            h('button', { type: 'button', class: 'icon-btn', 'aria-label': '往後', disabled: i === works.length - 1, onclick: function () { works.splice(i + 1, 0, works.splice(i, 1)[0]); updateDirty(); draw(); } }, '→'))));
      });
    }
    draw();
    return [group('作品（' + works.length + '）', [
      h('div', { class: 'row' }, h('button', { type: 'button', class: 'btn primary', onclick: function () { works.unshift(newWork()); updateDirty(); open(0); } }, '＋ 新增作品')),
      grid
    ], '這裡的順序就是作品案例頁的排列順序；成長時間線依日期排列。新作品預設「隱藏」，寫好再取消勾選。遊戲放在「遊戲」，不放這裡。')];
  }
  function renderWork(w, idx) {
    var s = state.data.site;
    var head = h('h2', { text: w.title.zh || '新作品' });
    var prefix = function () { return w.id; };
    if (!w.links) w.links = [];
    if (!w.gallery) w.gallery = [];
    return [
      h('div', { class: 'row' },
        h('button', { type: 'button', class: 'btn', onclick: function () { open(null); } }, '← 所有作品'),
        h('a', { class: 'btn link', href: '../works.html#work-' + encodeURIComponent(w.id), target: '_blank', rel: 'noopener' }, '在網站上看（已發布的版本）'),
        h('button', { type: 'button', class: 'btn danger', onclick: function () {
          if (!confirm('刪除作品「' + (w.title.zh || w.id) + '」？（圖片檔不會刪除）')) return;
          state.data.works.splice(idx, 1); updateDirty(); open(null);
        } }, '刪除作品')),
      h('section', { class: 'group' }, head,
        h('div', { class: 'grid2' },
          field('代號（英文小寫與 -，網址會用到）', textInput(w, 'id', { code: true })),
          field('顯示', h('div', { class: 'checks' }, checkbox(w, 'featured', '放在首頁'), checkbox(w, 'hidden', '隱藏（先不公開）')))),
        field('名稱', (function () { var el = biInput(w, 'title'); el.addEventListener('input', function () { head.textContent = w.title.zh || '新作品'; }); return el; })()),
        h('div', { class: 'grid3' },
          field('開始年月（時間線排序用）', textInput(w, 'date', { type: 'month' })),
          field('顯示的年份', textInput(w, 'year', { placeholder: '2025 – 2026' })),
          field('類別', select(w, 'category', s.categories.map(function (c) { return [c.key, c.label.zh]; })))),
        h('div', { class: 'grid3' },
          field('來源', select(w, 'origin', ORIGINS)),
          field('狀態', select(w, 'status', s.statuses.map(function (c) { return [c.key, c.label.zh]; }))),
          field('可用性', select(w, 'access', ACCESS))),
        field('一句話介紹', biInput(w, 'summary', { multiline: true })),
        field('負責的部分', biInput(w, 'role')),
        field('成長時間線上的一句話（學到什麼）', biInput(w, 'growth', { multiline: true })),
        field('重點（一行一項）', biLines(w, 'highlights')),
        field('技術（一行一項）', biLines(w, 'stack', { enPlaceholder: '英文名稱不同時才填，空白就用中文欄' })),
        field('附註（選填，顯示在詳細視窗底部）', biInput(w, 'note', { multiline: true }))),
      group('圖片', [
        field('封面', imageField(w, 'cover', prefix), '上傳的圖片會自動縮到 ' + MAX_IMG + 'px 寬並轉成 WebP。'),
        field('詳細視窗的多張畫面（兩張以上才會顯示切換縮圖）', gallery(w.gallery, prefix))
      ]),
      group('連結', linkList(w.links, bi('線上示範', 'Demo')), '站內示範的網址寫 demos/名稱/。連到 github.com 的連結會自動標示「原始碼」。第一個連結是主要按鈕。⚠ 正式營運中的系統不要放正式站網址。')
    ];
  }

  /* ================= 版面 ================= */
  function buildNav() {
    var nav = $('#nav'), sel = $('#nav-select');
    nav.innerHTML = ''; sel.innerHTML = '';
    SECTIONS.forEach(function (sec) {
      nav.appendChild(h('button', { type: 'button', 'data-id': sec.id, class: sec.id === state.section ? 'active' : '', onclick: function () { go(sec.id); } }, sec.label));
      sel.appendChild(h('option', { value: sec.id, text: sec.label }));
    });
    sel.value = state.section;
    sel.onchange = function () { go(sel.value); };
  }
  function go(id) {
    state.section = id; state.item = null;
    document.querySelectorAll('#nav button').forEach(function (b) { b.classList.toggle('active', b.getAttribute('data-id') === id); });
    $('#nav-select').value = id;
    renderSection(); window.scrollTo(0, 0);
  }
  function renderSection() {
    var sec = SECTIONS.filter(function (x) { return x.id === state.section; })[0] || SECTIONS[0];
    var ed = $('#editor');
    ed.innerHTML = '';
    var nodes = sec.render(state.data.site);
    (Array.isArray(nodes) ? nodes : [nodes]).forEach(function (n) { ed.appendChild(n); });
  }

  /* ================= 檢查與發布 ================= */
  // 下面照著 tools/build_site.py 的檢查。files 是儲存庫現在的檔案清單，null 表示讀不到，只看寫法。

  // 站內路徑指得到檔案嗎？資料夾要用 / 結尾；還沒產生的遊戲介紹頁也算
  function inSite(path, files) {
    try { path = decodeURIComponent(path); } catch (e) { /* 照原樣比對 */ }
    var parts = [];
    path.split('/').forEach(function (p) { if (p === '..') parts.pop(); else if (p && p !== '.') parts.push(p); });
    var file = parts.join('/');
    if (!file || /(^\.\.?|\/)$/.test(path)) file = (file ? file + '/' : '') + 'index.html';
    return !!files[file] || state.data.games.some(function (g) { return !g.hidden && (file === 'games/' + g.id + '.html' || file === 'en/games/' + g.id + '.html'); });
  }
  // 回傳網址哪裡不對，沒問題回傳空字串。建置時，不是 https: 這類小寫開頭、// 或 # 的網址都當成網站裡的檔案。
  // full：原樣放進子資料夾頁面的網址（開始玩、社群連結），不能寫相對路徑
  function linkError(href, files, full) {
    if (href !== href.trim()) return '前後多了空白';
    if (/^[a-z]+:/i.test(href)) {
      return /^[a-z]+:/.test(href) && (!/^http/.test(href) || /^https?:\/\/[^\/?#\s]/.test(href)) ? '' : '開頭要寫成小寫的 https://';
    }
    if (/^(\/\/|#)/.test(href)) return '';
    var path = href.split('#')[0].split('?')[0];
    var first = path.replace(/^[.\/]+/, '').split('/')[0];
    if (/@/.test(first)) return '信箱前面要加 mailto:';
    if (/\./.test(first) && !/\.(html|pdf|txt|xml|json|webp|png|jpe?g|svg|gif|mp4|zip)$/i.test(first)) return '少了開頭的 https://';
    if (full && href.charAt(0) !== '/') return '要寫完整的網址（https:// 開頭）';
    return files && !inSite(path, files) ? '網站裡沒有這個檔案' : '';
  }

  function validate(files) {
    var errs = [], warns = [];
    var s = state.data.site, works = state.data.works;
    var ids = {};
    var cats = s.categories.map(function (c) { return c.key; });
    var sts = s.statuses.map(function (c) { return c.key; });
    var has = function (options, v) { return options.some(function (o) { return o[0] === v; }); };
    var link = function (where, href, full) { var why = linkError(href, files, full); if (why) errs.push(where + '的網址「' + href + '」：' + why); };
    var pictures = function (where, paths) {
      paths.forEach(function (p) {
        if (p && files && !files[p] && !state.images[p]) errs.push(where + '找不到圖片 ' + p + '（草稿不會保存上傳的圖片，要重新上傳）');
      });
    };
    works.forEach(function (w) {
      var name = '作品「' + (w.title.zh || w.id) + '」';
      if (!/^[a-z0-9][a-z0-9-]*$/.test(w.id)) errs.push(name + '的代號只能用英文小寫、數字和 -');
      if (ids[w.id]) errs.push('作品代號重複：' + w.id);
      ids[w.id] = 1;
      if (!/^\d{4}-\d{2}$/.test(w.date)) errs.push(name + '的開始年月格式不對');
      if (!w.title.zh) errs.push(name + '沒有中文名稱');
      if (cats.indexOf(w.category) < 0) errs.push(name + '的類別不存在');
      if (sts.indexOf(w.status) < 0) errs.push(name + '的狀態不存在');
      if (!has(ORIGINS, w.origin)) errs.push(name + '沒有選來源');
      if (w.hidden) return;
      if (!w.cover) errs.push(name + '沒有封面圖');
      pictures(name, [w.cover].concat(w.gallery || []));
      (w.links || []).forEach(function (l) { if (!l.href || !l.label.zh) errs.push(name + '有連結沒填完'); else link(name, l.href); });
    });
    // 遊戲與消息：和 tools/build_site.py 的檢查一致，寫錯的話網站會產生失敗
    var gids = {}, hiddenGames = {};
    state.data.games.forEach(function (g) {
      var name = '遊戲「' + ttl(g, 'title') + '」';
      if (!/^[a-z0-9][a-z0-9-]*$/.test(g.id) || g.id === 'index') errs.push(name + '的代號只能用英文小寫、數字和 -');
      if (gids[g.id]) errs.push('遊戲代號重複：' + g.id);
      gids[g.id] = 1;
      if (!g.title.zh || !g.short.zh) errs.push(name + '沒有完整名稱或簡稱');
      if (g.hidden) { hiddenGames[g.id] = 1; return; }
      if (!has(STAGES, g.stage) || !has(MODES, g.mode)) errs.push(name + '的狀態或遊玩方式沒有選');
      if (!g.cover) errs.push(name + '沒有主圖');
      if (g.stage === 'dev' && g.play.length) errs.push(name + '是「試做」，不能放遊玩連結');
      if (g.stage !== 'dev' && !g.play.length) errs.push(name + '可以玩，但沒有遊玩連結');
      g.play.concat(g.links || []).forEach(function (l) { if (!l.href || !l.label.zh) errs.push(name + '有連結沒填完'); });
      g.play.forEach(function (l) { if (l.href) link(name, l.href, true); });
      (g.links || []).forEach(function (l) { if (l.href) link(name, l.href); });
      (g.shots || []).forEach(function (x) { if (!x.src || !x.alt.zh) errs.push(name + '有畫面沒有圖片或沒有說明'); });
      pictures(name, [g.cover, g.og_image].concat((g.shots || []).map(function (x) { return x.src; }), (g.shots || []).map(function (x) { return x.src_en; })));
      if (!state.data.news.some(function (n) { return n.game === g.id; })) warns.push(name + '還沒有任何消息');
    });
    var nids = {};
    state.data.news.forEach(function (n) {
      var name = '消息「' + ttl(n, 'title') + '」';
      if (!/^[a-z0-9][a-z0-9-]*$/.test(n.id)) errs.push(name + '的代號只能用英文小寫、數字和 -');
      if (nids[n.id]) errs.push('消息代號重複：' + n.id);
      nids[n.id] = 1;
      if (!/^\d{4}-\d{2}-\d{2}$/.test(n.date)) errs.push(name + '的日期格式不對');
      if (!n.title.zh) errs.push('有一則消息沒有標題（' + n.date + '）');
      if (n.game && !gids[n.game]) errs.push(name + '指定的遊戲不存在：' + n.game);
      if (!has(NEWS_TYPES, n.type)) errs.push(name + '沒有選種類');
      if (n.link && (!n.link.href || !n.link.label.zh)) errs.push(name + '的連結沒填完');
      else if (n.link && !hiddenGames[n.game]) link(name, n.link.href);
      if (n.date > today()) warns.push(name + '的日期在未來');
      if (n.items && n.items.zh.length && n.items.zh.length !== n.items.en.length) warns.push(name + '的更新項目，中英文數量不同');
    });
    var onSite = {};
    works.concat(state.data.games).forEach(function (x) { if (!x.hidden) onSite[x.id] = 1; });
    s.services.items.forEach(function (x) {
      x.examples.forEach(function (e) {
        if (!onSite[e]) errs.push('接案服務「' + ttl(x, 'title') + '」的例子' + (ids[e] || gids[e] ? '已經隱藏：' : '不存在：') + e);
      });
    });
    s.growth_page.milestones.forEach(function (m) { if (!/^\d{4}-\d{2}$/.test(m.date)) errs.push('里程碑「' + m.title.zh + '」的年月格式不對'); });
    [['discord', 'Discord'], ['threads', 'Threads'], ['itch', 'itch.io'], ['line_stickers', 'LINE 貼圖'], ['github', 'GitHub'], ['support', '贊助頁']].forEach(function (x) {
      if (s.settings[x[0]]) link('網站設定「' + x[1] + '」', s.settings[x[0]], true);
    });
    // 沒填英文的欄位
    var missing = 0;
    var shown = [s, state.data.news, state.data.games.filter(function (g) { return !g.hidden; }), works.filter(function (w) { return !w.hidden; })];
    (function walk(v) {
      if (v && typeof v === 'object' && !Array.isArray(v) && 'zh' in v && 'en' in v) {
        if (typeof v.zh === 'string' && v.zh && !v.en) missing++;
        return;
      }
      if (v && typeof v === 'object') Object.keys(v).forEach(function (k) { if (k !== 'stack') walk(v[k]); });
    })(shown);
    // 內文裡自己寫的 <a href="…">，網址漏了開頭一樣會讓建置失敗
    (JSON.stringify(shown).match(/href\s*=\s*\\?["'][^"'\\<>]*/g) || []).forEach(function (m) {
      var href = m.replace(/^href\s*=\s*\\?["']/, ''), why = linkError(href, null);
      if (why) errs.push('內文裡的連結「' + href + '」：' + why);
    });
    works.forEach(function (w) { if (!w.hidden && w.highlights.zh.length && !w.highlights.en.length) missing++; });
    if (missing) warns.push(missing + ' 個欄位沒有英文，英文版會先顯示中文');
    return { errs: errs, warns: warns };
  }
  function changedSections() {
    var before = JSON.parse(state.saved.site), now = state.data.site;
    var out = SECTIONS.filter(function (sec) {
      return sec.file ? changed(sec.file) : sec.keys.some(function (k) { return JSON.stringify(before[k]) !== JSON.stringify(now[k]); });
    }).map(function (sec) { return sec.label; });
    return out;
  }
  // 儲存庫現在有哪些檔案。讀不到就回傳 null：圖片和站內連結不在這裡檢查，建置時仍然會擋
  function repoFiles() {
    return gh('/{repo}/git/trees/' + encodeURIComponent(state.cfg.branch) + '?recursive=1').then(function (d) {
      if (d.truncated) return null;
      var files = Object.create(null);
      d.tree.forEach(function (x) { if (x.type === 'blob') files[x.path] = true; });
      return files;
    }).catch(function () { return null; });
  }
  var checking = false;
  $('#btn-save').addEventListener('click', function () {
    if (checking) return;
    checking = true;
    var box = $('#status'), before = box.textContent, kind = box.className;
    setStatus('檢查中…');
    repoFiles().then(function (files) {
      checking = false;
      box.textContent = before; box.className = kind;
      askToPublish(validate(files));
    });
  });
  function askToPublish(v) {
    if (v.errs.length) { alert('還不能發布：\n\n• ' + v.errs.join('\n• ')); return; }
    var parts = changedSections();
    var imgs = Object.keys(state.images);
    var sum = $('#save-summary'); sum.innerHTML = '';
    sum.appendChild(h('p', { text: '修改的區塊：' + (parts.join('、') || '（只有圖片）') }));
    if (imgs.length) sum.appendChild(h('p', { text: '新圖片 ' + imgs.length + ' 張，共 ' + kb(imgs.reduce(function (n, p) { return n + state.images[p].blob.size; }, 0)) }));
    if (v.warns.length) sum.appendChild(h('ul', { class: 'warn' }, v.warns.map(function (w) { return h('li', { text: w }); })));
    $('#commit-msg').value = '後台更新：' + (parts.join('、') || '圖片');
    var dlg = $('#save-dialog');
    dlg.returnValue = '';
    dlg.showModal();
    dlg.addEventListener('close', function onClose() {
      dlg.removeEventListener('close', onClose);
      if (dlg.returnValue === 'ok') publish($('#commit-msg').value.trim() || '後台更新');
    });
  }

  function publish(message) {
    var c = state.cfg;
    var files = KEYS.filter(changed).map(function (k) { return { key: k, path: FILES[k], text: text(k) }; });
    var imgs = Object.keys(state.images);
    $('#btn-save').disabled = true;
    setStatus('發布中…');
    var head, baseTree;
    gh('/{repo}/git/ref/heads/' + encodeURIComponent(c.branch)).then(function (ref) {
      head = ref.object.sha;
      return gh('/{repo}/git/commits/' + head);
    }).then(function (commit) {
      baseTree = commit.tree.sha;
      // 檢查別人（或另一個分頁）是不是在載入後也改了內容
      return Promise.all(files.map(function (f) {
        return gh('/{repo}/contents/' + f.path + '?ref=' + head).then(function (d) { return d.sha === state.sha[f.key] ? null : f.path; }, function (e) { if (e.status === 404) return null; throw e; });
      }));
    }).then(function (conflicts) {
      conflicts = conflicts.filter(Boolean);
      if (conflicts.length && !confirm('在你載入之後，' + conflicts.join('、') + ' 已經被更新過（可能是另一個分頁或電腦）。\n\n繼續發布會用你的版本蓋掉那些更新。要繼續嗎？')) {
        throw new Error('已取消發布');
      }
      var blobs = files.map(function (f) { return gh('/{repo}/git/blobs', { method: 'POST', body: { content: utf8ToB64(f.text), encoding: 'base64' } }).then(function (b) { return { path: f.path, sha: b.sha }; }); })
        .concat(imgs.map(function (p) {
          return state.images[p].blob.arrayBuffer().then(function (buf) {
            return gh('/{repo}/git/blobs', { method: 'POST', body: { content: bytesToB64(new Uint8Array(buf)), encoding: 'base64' } });
          }).then(function (b) { return { path: p, sha: b.sha }; });
        }));
      return Promise.all(blobs);
    }).then(function (blobs) {
      return gh('/{repo}/git/trees', { method: 'POST', body: { base_tree: baseTree, tree: blobs.map(function (b) { return { path: b.path, mode: '100644', type: 'blob', sha: b.sha }; }) } });
    }).then(function (tree) {
      return gh('/{repo}/git/commits', { method: 'POST', body: { message: message, tree: tree.sha, parents: [head] } });
    }).then(function (commit) {
      return gh('/{repo}/git/refs/heads/' + encodeURIComponent(c.branch), { method: 'PATCH', body: { sha: commit.sha } }).then(function () { return commit; });
    }).then(function (commit) {
      files.forEach(function (f) { state.saved[f.key] = f.text; });
      return Promise.all(files.map(function (f) {
        return gh('/{repo}/contents/' + f.path + '?ref=' + commit.sha).then(function (d) { state.sha[f.key] = d.sha; });
      })).then(function () {
        imgs.forEach(function (p) { delete state.images[p]; }); // 圖片已在儲存庫，預覽改用網站上的檔案（上線前可能暫時看不到）
        updateDirty();
        renderSection();
        watchBuild(commit.sha);
      });
    }).catch(function (e) {
      setStatus('發布失敗：' + e.message, 'error');
      $('#btn-save').disabled = !dirty();
      if (e.status === 401) alert('權杖無效或已過期，請登出後重新登入。修改仍保留在這台電腦的草稿。');
      else if (e.status === 403 || e.status === 404) alert('沒有寫入權限：請確認權杖的 Contents 是 Read and write。');
      else if (e.status === 409 || e.status === 422) alert('發布時剛好有其他更新，請再按一次「儲存並發布」。');
    });
  }

  // 追蹤 GitHub Actions 的建置進度（權杖沒有 Actions 讀取權限時，只顯示連結）
  function watchBuild(sha) {
    var c = state.cfg, tries = 0;
    var link = 'https://github.com/' + c.owner + '/' + c.repo + '/actions';
    setStatus('已發布，網站重新產生中（約 1–2 分鐘）…', 'ok');
    (function poll() {
      tries++;
      gh('/{repo}/actions/runs?head_sha=' + sha + '&per_page=5').then(function (d) {
        var run = (d.workflow_runs || []).filter(function (r) { return /build/i.test(r.name || r.path || ''); })[0] || (d.workflow_runs || [])[0];
        if (run && run.status === 'completed') {
          if (run.conclusion === 'success') setStatus('網站已更新 ✓（瀏覽器若還是舊的，重新整理一次）', 'ok');
          else setStatus('網站建置失敗，請到 GitHub Actions 看原因：' + link, 'error');
          return;
        }
        if (tries < 60) setTimeout(poll, 5000);
      }).catch(function (e) {
        if (e.status === 403) setStatus('已發布，約 1–2 分鐘後上線（進度：' + link + '）', 'ok');
        else if (tries < 60) setTimeout(poll, 8000);
      });
    })();
  }

  /* ================= 開始 ================= */
  var cfg0 = loadCfg();
  if (cfg0 && cfg0.token) { state.cfg = cfg0; start(); } else showLogin();
})();
