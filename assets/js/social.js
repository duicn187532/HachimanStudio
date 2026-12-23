/* HACHIMAN STUDIO — 遊戲庫的點擊數、讚／倒讚、留言（no dependencies）。
   只在遊戲庫和遊戲介紹頁載入；後端連不上時，這些區塊保持隱藏，頁面其他部分照常。 */
(function () {
  'use strict';

  var API = document.currentScript && document.currentScript.getAttribute('data-api');
  if (!API || !window.fetch) return;

  var EN = /^en/i.test(document.documentElement.lang);
  var T = EN
    ? { anon: 'Anonymous cat friend', none: 'No comments yet. Be the first.', sent: 'Posted. Thank you!', wait: 'Got it. It will appear after I have read it.',
        empty: 'Please write something first.', long: 'That is too long.', link: 'Links are not allowed in comments.', fast: 'Please wait a moment before posting again.',
        daily: 'That is enough for today. Come back tomorrow.', fail: 'Could not send it. Please try again later.' }
    : { anon: '匿名貓友', none: '還沒有人留言，來當第一個。', sent: '已送出，謝謝！', wait: '收到了，我看過之後就會顯示。',
        empty: '先寫一點內容。', long: '太長了。', link: '留言不能放網址。', fast: '等一下再送。',
        daily: '今天留很多了，明天再來。', fail: '沒有送出去，晚點再試一次。' };

  function all(sel) { return Array.prototype.slice.call(document.querySelectorAll(sel)); }
  function get(path) {
    return fetch(API + path).then(function (r) { return r.ok ? r.json() : Promise.reject(r); });
  }
  /* 內容用純文字送出，不觸發跨網域的預檢請求 */
  function post(path, data, keep) {
    return fetch(API + path, { method: 'POST', body: JSON.stringify(data), keepalive: !!keep })
      .then(function (r) { return r.json().then(function (j) { return r.ok ? j : Promise.reject(j); }); });
  }
  function put(game, name, value) {
    all('[data-stats="' + game + '"] [data-n="' + name + '"]').forEach(function (el) { el.textContent = value; });
  }

  /* ---------- 點擊 ---------- */
  var quiet = navigator.globalPrivacyControl || navigator.doNotTrack === '1';
  function hit(game) {
    if (!quiet) post('/play', { game: game }, true).catch(function () {});
  }
  function onClick(e) {
    var a = e.target.closest && e.target.closest('a[data-play]');
    if (a) hit(a.getAttribute('data-play'));
  }
  document.addEventListener('click', onClick);
  document.addEventListener('auxclick', function (e) { if (e.button === 1) onClick(e); });

  var page = document.querySelector('[data-game]');
  var game = page && page.getAttribute('data-game');
  var counted = game && !quiet ? post('/play', { game: game }).catch(function () {}) : Promise.resolve();

  /* ---------- 數字 ---------- */
  counted.then(function () { return get('/stats'); }).then(function (s) {
    all('[data-stats]').forEach(function (box) {
      var id = box.getAttribute('data-stats');
      var g = s.games[id] || {};
      ['plays', 'up', 'down', 'comments'].forEach(function (k) { put(id, k, g[k] || 0); });
      box.hidden = false;
    });
  }).catch(function () {});

  if (!game) return;

  /* ---------- 讚／倒讚 ---------- */
  var KEY = 'hs-vote-' + game;
  var mine = 0;
  try { mine = Number(localStorage.getItem(KEY)) || 0; } catch (e) { /* 不能存就當沒按過 */ }
  var buttons = all('[data-vote]');
  function paint() {
    buttons.forEach(function (b) { b.setAttribute('aria-pressed', String(Number(b.getAttribute('data-vote')) === mine)); });
  }
  paint();
  buttons.forEach(function (b) {
    b.addEventListener('click', function () {
      var v = Number(b.getAttribute('data-vote'));
      var next = v === mine ? 0 : v;
      b.disabled = true;
      post('/vote', { game: game, vote: next }).then(function (r) {
        mine = r.vote;
        try { localStorage.setItem(KEY, String(mine)); } catch (e) { /* 同上 */ }
        put(game, 'up', r.up);
        put(game, 'down', r.down);
        paint();
      }).catch(function () {}).then(function () { b.disabled = false; });
    });
  });

  /* ---------- 留言 ---------- */
  var box = document.querySelector('[data-comments]');
  if (!box) return;
  var list = box.querySelector('.cm-list');
  var form = box.querySelector('.cm-form');
  var status = box.querySelector('.cm-status');
  var send = form.querySelector('button[type="submit"]');

  /* 名字和內容一律當純文字放進頁面 */
  function row(c) {
    var li = document.createElement('li');
    var head = document.createElement('small');
    var when = new Date(c.at);
    head.textContent = (c.name || T.anon) + '　' + when.getFullYear() + '.' + (when.getMonth() + 1) + '.' + when.getDate();
    var body = document.createElement('p');
    body.textContent = c.body;
    li.appendChild(head);
    li.appendChild(body);
    return li;
  }
  function load() {
    return get('/comments?game=' + encodeURIComponent(game)).then(function (d) {
      list.textContent = '';
      d.comments.forEach(function (c) { list.appendChild(row(c)); });
      if (!d.comments.length) {
        var li = document.createElement('li');
        li.textContent = T.none;
        list.appendChild(li);
      }
      put(game, 'comments', d.comments.length);
      var note = box.querySelector('[data-review]');
      if (note) note.hidden = !d.review;
      box.hidden = false;
      if (location.hash === '#comments') box.scrollIntoView();
    });
  }
  load().catch(function () {});

  form.addEventListener('submit', function (e) {
    e.preventDefault();
    send.disabled = true;
    status.textContent = '';
    post('/comment', { game: game, name: form.elements.name.value, body: form.elements.body.value, website: form.elements.website.value })
      .then(function (r) {
        status.textContent = r.status === 'shown' ? T.sent : T.wait;
        form.elements.body.value = '';
        if (r.status === 'shown') return load();
      })
      .catch(function (r) { status.textContent = T[r && r.error] || T.fail; })
      .then(function () { send.disabled = false; });
  });
}());
