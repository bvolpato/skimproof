(() => {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const marks = JSON.parse($('#marks').textContent), strip = $('.strip'), out = $('.readout'), total = strip.children.length, rest = out.textContent;
  const ticks = new Map([...strip.children].map((t) => [t.dataset.s, t]));
  const units = (e) => new Set((e.dataset.u || '').split(' ').filter(Boolean));
  const sentences = $$('details.s'), figures = $$('figure[data-u]');
  const shares = (a, b) => [...a].some((x) => b.has(x));
  let pinned = null;
  const list = (n) => n.length < 2 ? String(n[0]) : n.slice(0, -1).join(', ') + ' and ' + n[n.length - 1];
  const light = (ids) => { strip.classList.toggle('sel', ids.length > 0); for (const [id, t] of ticks) t.classList.toggle('on', ids.includes(id)); };
  const say = (...parts) => out.replaceChildren(...parts);
  const el = (tag, text) => { const n = document.createElement(tag); n.textContent = text; return n; };

  function from(s) {
    const ids = (s.dataset.s || '').split(' ').filter((i) => ticks.has(i)), n = ids.map((i) => marks[i][0]);
    light(ids);
    if (n.length) say('This comes from ', el('b', `${n.length > 1 ? 'sentences' : 'sentence'} ${list(n)}`), ` of ${total} in the original.`); else say('This rests on a figure, not on a sentence.');
    const mine = units(s); for (const f of figures) f.classList.toggle('hit', shares(units(f), mine));
  }
  function read(id) {
    const [n, text, why] = marks[id];
    light([id]); strip.setAttribute('aria-valuenow', n); strip.setAttribute('aria-valuetext', text);
    say(el('b', `Sentence ${n} of ${total}`), why ? `, left out (${why}): ` : ', used here: ', el('q', text));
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
  const at = (x) => { const r = strip.getBoundingClientRect(), i = Math.max(0, Math.min(total - 1, Math.floor((x - r.left) / r.width * total))); return strip.children[i].dataset.s; };
  strip.addEventListener('pointermove', (e) => read(at(e.clientX)));
  strip.addEventListener('pointerleave', clear);
  strip.addEventListener('click', (e) => { const id = at(e.clientX), s = sentences.find((x) => (x.dataset.s || '').split(' ').includes(id)); pinned = () => read(id); read(id); if (s) { s.classList.add('hit'); s.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); } });
  strip.addEventListener('keydown', (e) => {
    const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key]; if (!step) return;
    e.preventDefault(); const i = Math.max(0, Math.min(total - 1, +strip.getAttribute('aria-valuenow') - 1 + step)), id = strip.children[i].dataset.s; pinned = () => read(id); read(id);
  });
})();
