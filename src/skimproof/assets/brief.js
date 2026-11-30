(() => {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const data = JSON.parse($('#data').textContent), many = data.length > 1 || !!data[0]?.k;
  const at = new Map(), docs = new Map(data.map((d) => [d.k, d]));
  for (const d of data) d.s.forEach((x, i) => at.set(x[0], [d, i]));
  const strips = new Map($$('.strip').map((e) => [e.dataset.k, e])), out = $('.readout') || document.createElement('p'), rest = out.textContent;
  const units = (e) => new Set((e.dataset.u || '').split(' ').filter(Boolean));
  const statements = $$('.s'), figures = $$('figure[data-u]');
  const shares = (a, b) => [...a].some((x) => b.has(x));
  const list = (n) => n.length < 2 ? String(n[0]) : n.slice(0, -1).join(', ') + ' and ' + n[n.length - 1];
  const el = (tag, text, cls) => { const n = document.createElement(tag); if (text !== undefined) n.textContent = text; if (cls) n.className = cls; return n; };
  const say = (...parts) => out.replaceChildren(...parts);
  const short = (t) => t.length > 260 ? t.slice(0, 250).replace(/\s\S*$/, '') + '…' : t;
  const ids = (s) => (s.dataset.s || '').split(' ').filter((i) => at.has(i));
  let pinned = null;

  function light(sel) {
    for (const s of strips.values()) s.replaceChildren();
    for (const g of $$('.grp.on')) g.classList.remove('on');
    for (const id of sel) {
      const [d, i] = at.get(id), strip = strips.get(d.k), mark = el('i');
      mark.style.left = 100 * i / d.s.length + '%'; mark.style.width = 100 / d.s.length + '%';
      strip.append(mark); strip.closest('.grp')?.classList.add('on');
    }
  }
  function from(s) {
    const sel = ids(s); light(sel);
    if (!sel.length) say($('.parts') ? 'This rests on code, not on a sentence.' : 'This rests on a figure, not on a sentence.');
    else {
      const by = new Map(); for (const id of sel) { const [d, i] = at.get(id); by.set(d, [...(by.get(d) || []), i + 1]); }
      const parts = ['This comes from ']; let k = 0;
      for (const [d, n] of by) {
        if (k) parts.push(k === by.size - 1 ? ' and ' : ', '); k++;
        parts.push(el('b', `${n.length > 1 ? 'sentences' : 'sentence'} ${list(n)}`), many ? ` of ${d.name}` : ` of ${d.s.length} in the original`);
      }
      say(...parts, '.');
    }
    const mine = units(s); for (const f of figures) f.classList.toggle('hit', shares(units(f), mine));
  }
  function read(id) {
    const [d, i] = at.get(id), [, text, why] = d.s[i], strip = strips.get(d.k);
    light([id]); strip.setAttribute('aria-valuenow', i + 1); strip.setAttribute('aria-valuetext', text);
    say(el('b', `${many ? d.name + ', sentence' : 'Sentence'} ${i + 1} of ${d.s.length}`), why.startsWith('Not used') ? ', not used: ' : why ? `, left out (${why[0].toLowerCase() + why.slice(1)}): ` : ', used here: ', el('q', short(text)));
  }
  function clear() {
    for (const f of figures) f.classList.remove('hit'); for (const s of statements) s.classList.remove('hit');
    if (pinned) return pinned();
    light([]); out.textContent = rest;
  }
  function opened(s, on) { pinned = on ? () => from(s) : null; if (on) from(s); else clear(); }
  for (const s of statements) {
    s.addEventListener('mouseenter', () => from(s)); s.addEventListener('mouseleave', clear); s.addEventListener('focusin', () => from(s));
    if (s.tagName === 'DETAILS') s.addEventListener('toggle', () => opened(s, s.open));
    else s.addEventListener('click', (e) => {
      if (e.target.closest('a') || String(getSelection())) return;
      const row = s.nextElementSibling, on = row.hidden; row.hidden = !on; s.classList.toggle('open', on); $('button', s).setAttribute('aria-expanded', on); opened(s, on);
    });
  }
  for (const f of figures) {
    const mine = units(f), big = $('#zoom');
    f.addEventListener('mouseenter', () => { const sel = []; for (const s of statements) { const y = shares(units(s), mine); s.classList.toggle('hit', y); if (y) sel.push(...ids(s)); } light(sel); say('This figure supports the highlighted statements.'); });
    f.addEventListener('mouseleave', clear);
    $('.zoom', f)?.addEventListener('click', () => { const i = $('img', big), o = $('img', f); i.src = o.src; i.alt = o.alt; i.classList.add('fit'); big.showModal(); });
  }
  const zoom = $('#zoom'); zoom?.addEventListener('click', (e) => { if (e.target === zoom) zoom.close(); else if (e.target.tagName === 'IMG') e.target.classList.toggle('fit'); });
  for (const [k, strip] of strips) {
    const d = docs.get(k), total = d.s.length;
    const id = (x) => { const r = strip.getBoundingClientRect(); return d.s[Math.max(0, Math.min(total - 1, Math.floor((x - r.left) / r.width * total)))][0]; };
    strip.addEventListener('pointermove', (e) => { if (e.pointerType === 'mouse') read(id(e.clientX)); });
    strip.addEventListener('pointerleave', clear);
    strip.addEventListener('click', (e) => { const i = id(e.clientX), s = statements.find((x) => ids(x).includes(i)); pinned = () => read(i); read(i); if (s) { s.classList.add('hit'); s.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); } });
    strip.addEventListener('keydown', (e) => {
      const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key]; if (!step) return;
      e.preventDefault(); const i = d.s[Math.max(0, Math.min(total - 1, +strip.getAttribute('aria-valuenow') - 1 + step))][0]; pinned = () => read(i); read(i);
    });
  }
  // What was left out can be thousands of sentences, so build each list when it opens.
  for (const box of $$('.lo')) box.addEventListener('toggle', () => {
    if (!box.open || box.dataset.done) return;
    box.dataset.done = '1'; let last = null;
    docs.get(box.dataset.k).s.forEach(([, text, why], i) => {
      const kind = why.split(':')[0]; if (!why || (box.dataset.kind && kind !== box.dataset.kind)) return;
      const note = box.dataset.kind ? why.slice(kind.length + 1).trim() : why.replace(/^Not used: /, '');
      if (note !== last && note) box.append(el('p', note[0].toUpperCase() + note.slice(1), 'note'));
      last = note;
      const p = el('p'), many = text.includes('\n'); p.append(el('b', String(i + 1)), many ? '' : text); box.append(p); if (many) box.append(el('pre', text));
    });
  });
  for (const b of $$('.copy')) b.addEventListener('click', () => navigator.clipboard?.writeText($('pre', b.parentElement).textContent).then(() => { b.textContent = 'Copied'; setTimeout(() => { b.textContent = 'Copy'; }, 1500); }));
  const pic = $('.parts svg');
  if (pic) for (const b of $$('a.b', pic)) {
    const n = b.dataset.n, set = (on) => { pic.classList.toggle('on', on); for (const p of $$('path.e', pic)) p.classList.toggle('hi', on && (p.dataset.a === n || p.dataset.b === n)); for (const o of $$('a.b', pic)) o.classList.toggle('hi', on && (o === b || $$('path.e.hi', pic).some((p) => p.dataset.a === o.dataset.n || p.dataset.b === o.dataset.n))); };
    for (const x of ['mouseenter', 'focus']) b.addEventListener(x, () => set(true)); for (const x of ['mouseleave', 'blur']) b.addEventListener(x, () => set(false));
  }
  const toc = $('.toc details');
  if (toc) {
    const wide = matchMedia('(min-width:76rem)'), set = () => { toc.open = wide.matches; }; set(); wide.addEventListener('change', set);
    const links = new Map($$('.toc a').map((a) => [a.getAttribute('href').slice(1), a])), spots = [...links.keys()].map((i) => document.getElementById(i)).filter(Boolean);
    const mark = () => { let now = spots[0]; for (const x of spots) if (x.getBoundingClientRect().top < 140) now = x; for (const [i, a] of links) { a.classList.toggle('now', i === now?.id); a.parentElement.classList.remove('here'); } let li = links.get(now?.id)?.parentElement; while (li) { li.classList.add('here'); li = li.parentElement.closest('li'); } };
    addEventListener('scroll', mark, { passive: true }); mark();
    for (const a of links.values()) a.addEventListener('click', () => { if (!wide.matches) toc.open = false; });
  }
})();
