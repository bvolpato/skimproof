(() => {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const marks = JSON.parse($('#marks').textContent), strips = $$('.strip'), out = $('.readout'), rest = out.textContent, many = strips.length > 1;
  const ticks = new Map(strips.flatMap((s) => [...s.children].map((t) => [t.dataset.s, t])));
  const home = (id) => ticks.get(id).parentElement;
  const units = (e) => new Set((e.dataset.u || '').split(' ').filter(Boolean));
  const sentences = $$('details.s'), figures = $$('figure[data-u]');
  const shares = (a, b) => [...a].some((x) => b.has(x));
  let pinned = null;
  const list = (n) => n.length < 2 ? String(n[0]) : n.slice(0, -1).join(', ') + ' and ' + n[n.length - 1];
  const light = (ids) => { for (const s of strips) s.classList.toggle('sel', ids.length > 0); for (const [id, t] of ticks) t.classList.toggle('on', ids.includes(id)); };
  const say = (...parts) => out.replaceChildren(...parts);
  const el = (tag, text) => { const n = document.createElement(tag); n.textContent = text; return n; };

  function from(s) {
    const ids = (s.dataset.s || '').split(' ').filter((i) => ticks.has(i));
    light(ids);
    if (!ids.length) say('This rests on a figure, not on a sentence.');
    else {
      const by = new Map(); for (const i of ids) { const h = home(i); by.set(h, [...(by.get(h) || []), marks[i][0]]); }
      const parts = ['This comes from ']; let k = 0;
      for (const [h, n] of by) {
        if (k) parts.push(k === by.size - 1 ? ' and ' : ', '); k++;
        parts.push(el('b', `${n.length > 1 ? 'sentences' : 'sentence'} ${list(n)}`), many ? ` of ${h.dataset.doc}` : ` of ${h.children.length} in the original`);
      }
      say(...parts, '.');
    }
    const mine = units(s); for (const f of figures) f.classList.toggle('hit', shares(units(f), mine));
  }
  function read(id) {
    const [n, text, why] = marks[id], h = home(id);
    light([id]); h.setAttribute('aria-valuenow', n); h.setAttribute('aria-valuetext', text);
    say(el('b', `${many ? h.dataset.doc + ', sentence' : 'Sentence'} ${n} of ${h.children.length}`), why ? `, left out (${why}): ` : ', used here: ', el('q', text));
  }
  function clear() {
    for (const f of figures) f.classList.remove('hit'); for (const s of sentences) s.classList.remove('hit');
    if (pinned) return pinned();
    light([]); out.textContent = rest;
  }
  for (const s of sentences) {
    s.addEventListener('mouseenter', () => from(s)); s.addEventListener('mouseleave', clear);
    s.addEventListener('focusin', () => from(s));
    s.addEventListener('toggle', () => { pinned = s.open ? () => from(s) : null; if (s.open) from(s); else clear(); });
  }
  for (const f of figures) {
    const mine = units(f);
    f.addEventListener('mouseenter', () => { const ids = []; for (const s of sentences) { const y = shares(units(s), mine); s.classList.toggle('hit', y); if (y) ids.push(...(s.dataset.s || '').split(' ')); } light(ids.filter((i) => ticks.has(i))); say('This figure supports the highlighted sentences.'); });
    f.addEventListener('mouseleave', clear);
  }
  for (const strip of strips) {
    const total = strip.children.length;
    const at = (x) => { const r = strip.getBoundingClientRect(), i = Math.max(0, Math.min(total - 1, Math.floor((x - r.left) / r.width * total))); return strip.children[i].dataset.s; };
    strip.addEventListener('pointermove', (e) => read(at(e.clientX)));
    strip.addEventListener('pointerleave', clear);
    strip.addEventListener('click', (e) => { const id = at(e.clientX), s = sentences.find((x) => (x.dataset.s || '').split(' ').includes(id)); pinned = () => read(id); read(id); if (s) { s.classList.add('hit'); s.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); } });
    strip.addEventListener('keydown', (e) => {
      const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key]; if (!step) return;
      e.preventDefault(); const i = Math.max(0, Math.min(total - 1, +strip.getAttribute('aria-valuenow') - 1 + step)), id = strip.children[i].dataset.s; pinned = () => read(id); read(id);
    });
  }
})();
