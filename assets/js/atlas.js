(() => {
  const zh = document.documentElement.lang.startsWith('zh');
  const controls = document.querySelector('.game-switch');
  if (controls) {
    controls.hidden = false;
    const buttons = [...controls.querySelectorAll('button')];
    const select = game => {
      buttons.forEach(b => b.setAttribute('aria-pressed', String(b.value === game)));
      document.querySelectorAll('[data-book]').forEach(b => { b.hidden = !!game && b.dataset.book !== game; });
    };
    const restore = () => {
      const game = new URL(location.href).searchParams.get('game');
      select(buttons.some(b => b.value === game) ? game : '');
    };
    controls.addEventListener('click', e => {
      const b = e.target.closest('button');
      if (!b) return;
      const url = new URL(location.href);
      if (b.value) url.searchParams.set('game', b.value);
      else url.searchParams.delete('game');
      history.pushState(null, '', url);
      select(b.value);
    });
    window.addEventListener('popstate', restore);
    restore();
    return;
  }
  const atlas = document.querySelector('[data-tool]');
  if (!atlas) return;
  const form = atlas.querySelector('form');
  const list = atlas.querySelector('.atlas-grid');
  const cards = [...list.children];
  const field = key => form.elements.namedItem(key);
  const val = key => Number(field(key).value);
  const output = form.querySelector('output');
  const money = v => v.toLocaleString(zh ? 'zh-TW' : 'en-US');
  const name = el => el.querySelector('h3').textContent;
  function ending() {
    if (field('end').value === 'win') {
      if (field('jackpot').checked) return 'jackpot';
      if (!val('taken')) return 'untouched';
      if (val('time') < 40) return 'flash';
      if (val('hp') === 1) return 'last';
      if (val('blocked') >= 11) return 'lids';
      return 'rich';
    }
    if (val('peak') <= 87) return 'zen';
    if (val('peak') >= 80000) return 'close';
    if (val('time') < 18) return 'door';
    if (val('best') >= 8) return 'chain';
    return val('peak') >= 50000 ? 'middle' : 'poor';
  }
  function update() {
    form.querySelectorAll('[data-mode]').forEach(group => {
      group.hidden = field('end').value !== group.dataset.mode;
      group.querySelectorAll('input').forEach(input => { input.disabled = group.hidden; });
    });
    const valid = form.checkValidity();
    cards.forEach(card => {
      card.classList.remove('match');
      card.hidden = false;
      const result = card.querySelector('[data-result]');
      if (result) result.textContent = '';
    });
    if (!valid) {
      output.textContent = zh ? '請確認數字在允許範圍內。' : 'Check the number ranges.';
      return;
    }
    if (atlas.dataset.tool === 'titles') {
      const card = cards.find(el => el.dataset.ending === ending());
      card.classList.add('match');
      output.textContent = (zh ? '本局稱號　' : 'Your title · ') + name(card);
      return;
    }
    if (atlas.dataset.tool === 'weapons') {
      const score = card => Number(card.dataset.stars.split(',')[val('metric')]);
      const sorted = [...cards].sort((a, b) => score(b) - score(a));
      sorted.forEach(card => {
        list.append(card);
        card.hidden = !!field('kind').value && field('kind').value !== card.dataset.kind;
      });
      const top = sorted.filter(x => !x.hidden);
      output.textContent = (zh ? '最高星等　' : 'Top rating · ') + top.filter(x => score(x) === score(top[0])).map(name).join(' / ');
      return;
    }
    if (atlas.dataset.tool === 'crops') {
      const ready = [];
      cards.forEach(card => {
        const day = val('day') + Number(card.dataset.days);
        const diff = money(val('plots') * Number(card.dataset.diff));
        if (day <= 14) ready.push(name(card));
        card.querySelector('[data-result]').textContent = day > 14
          ? (zh ? '來不及在試玩版收成' : 'After the demo ends')
          : (zh ? '第 ' + day + ' 天收成 · 共 +' : 'Harvest day ' + day + ' · +') + diff;
      });
      output.textContent = zh ? '試玩期內可收成 ' + ready.length + ' 種，假設已有種子且每天澆水。' : ready.length + ' ready before the demo ends, assuming seeds in hand and daily watering.';
      return;
    }
    for (const card of cards) {
      const d = card.dataset;
      if (atlas.dataset.tool === 'crew') {
        card.hidden = Number(d.cost) > val('budget') || (!!field('role').value && !d.tags.split(' ').includes(field('role').value));
      } else {
        const ingredients = [...card.querySelectorAll('[data-ingredient]')];
        card.hidden = !!field('item').value && !ingredients.some(el => el.dataset.ingredient === field('item').value);
        const count = val('count');
        const base = Number(d.price);
        const price = Math.round(base * val('fame') / 100) + (field('flowers').checked ? 5 : 0) +
          (field('perfect').checked ? Math.round(base / 5) : 0);
        const supplies = ingredients.map(el => el.textContent.split(' × ')[0] + ' × ' + Number(el.dataset.qty) * count);
        card.querySelector('[data-result]').textContent = (zh ? count + ' 份需 ' : count + ' servings · ') + supplies.join(' + ') +
          (zh ? '，合計 ' : ' · Total ') + money(price * count);
      }
    }
    const total = cards.filter(c => !c.hidden).length;
    output.textContent = total ? (zh ? '符合條件　' + total + ' / ' + cards.length : total + ' of ' + cards.length + ' matches')
      : (zh ? '沒有符合的船員，試試提高罐罐上限。' : 'No matches. Try a higher budget.');
  }
  form.addEventListener('reset', () => requestAnimationFrame(update));
  form.addEventListener('input', update);
  form.addEventListener('submit', e => { e.preventDefault(); update(); });
  update();
  form.hidden = false;
})();
