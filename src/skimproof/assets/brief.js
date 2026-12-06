(() => {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const el = (tag, text, cls) => { const n = document.createElement(tag); if (text !== undefined) n.textContent = text; if (cls) n.className = cls; return n; };
  let proofs;
  const loadProofs = () => {
    if (proofs) return proofs;
    const raw = $('#proofs')?.textContent;
    proofs = raw ? JSON.parse(raw) : [];
    return proofs;
  };
  const hydrate = (host) => {
    if (!host) return;
    const target = host.dataset.p !== undefined ? host : host.querySelector('[data-p]');
    if (!target || target.dataset.p === '') return;
    const html = loadProofs()[+target.dataset.p];
    target.dataset.p = '';
    if (html) target.insertAdjacentHTML('beforeend', html);
  };

  let data, many, at, docs;
  const loadData = () => {
    if (data) return data;
    const raw = $('#data')?.textContent;
    data = raw ? JSON.parse(raw) : [];
    many = data.length > 1 || !!data[0]?.k;
    at = new Map(); docs = new Map(data.map((d) => [d.k, d]));
    for (const d of data) d.s.forEach((x, i) => at.set(x[0], [d, i]));
    return data;
  };

  const strips = new Map($$('.strip').map((e) => [e.dataset.k, e])), out = $('.readout'), rest = out?.textContent || '';
  const statements = $$('.s'), figures = $$('figure[data-u]');
  const units = (e) => new Set((e.dataset.u || '').split(' ').filter(Boolean));
  const shares = (a, b) => [...a].some((x) => b.has(x));
  const list = (n) => n.length < 2 ? String(n[0]) : n.slice(0, -1).join(', ') + ' and ' + n[n.length - 1];
  const say = (...parts) => { if (out) out.replaceChildren(...parts); };
  const short = (t) => t.length > 260 ? t.slice(0, 250).replace(/\s\S*$/, '') + '…' : t;
  const ids = (s) => { loadData(); return (s.dataset.s || '').split(' ').filter((i) => at.has(i)); };
  const activeStrips = new Set(), activeGrps = new Set(), activeHits = new Set();
  let pinned = null;

  function clearHits() {
    for (const n of activeHits) n.classList.remove('hit');
    activeHits.clear();
  }
  function addHit(n) { n.classList.add('hit'); activeHits.add(n); }

  function light(sel) {
    for (const s of activeStrips) s.replaceChildren();
    activeStrips.clear();
    for (const g of activeGrps) g.classList.remove('on');
    activeGrps.clear();
    if (!sel.length || !strips.size) return;
    loadData();
    for (const id of sel) {
      const pair = at.get(id); if (!pair) continue;
      const [d, i] = pair, strip = strips.get(d.k); if (!strip) continue;
      const mark = el('i');
      mark.style.left = 100 * i / d.s.length + '%'; mark.style.width = 100 / d.s.length + '%';
      strip.append(mark); activeStrips.add(strip);
      const grp = strip.closest('.grp'); if (grp) { grp.classList.add('on'); activeGrps.add(grp); }
    }
  }
  function from(s) {
    if (strips.size) {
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
    }
    clearHits();
    if (figures.length) {
      const mine = units(s);
      for (const f of figures) if (shares(units(f), mine)) addHit(f);
    }
  }
  function read(id) {
    loadData();
    const [d, i] = at.get(id), [, text, why] = d.s[i], strip = strips.get(d.k);
    light([id]); strip.setAttribute('aria-valuenow', i + 1); strip.setAttribute('aria-valuetext', text);
    say(el('b', `${many ? d.name + ', sentence' : 'Sentence'} ${i + 1} of ${d.s.length}`), why.startsWith('Not used') ? ', not used: ' : why ? `, left out (${why[0].toLowerCase() + why.slice(1)}): ` : ', used here: ', el('q', short(text)));
  }
  function clear() {
    clearHits();
    if (pinned) return pinned();
    light([]); if (out) out.textContent = rest;
  }
  function opened(s, on) { pinned = on ? () => from(s) : null; if (on) from(s); else clear(); }

  for (const s of statements) {
    if (s.tagName === 'DETAILS') {
      s.addEventListener('toggle', () => { if (s.open) hydrate(s); opened(s, s.open); });
    } else {
      s.addEventListener('click', (e) => {
        if (e.target.closest('a') || String(getSelection())) return;
        const row = s.nextElementSibling, on = row.hidden;
        if (on) hydrate(row);
        row.hidden = !on; s.classList.toggle('open', on); $('button', s).setAttribute('aria-expanded', on); opened(s, on);
      });
    }
  }
  for (const d of $$('details[data-p]:not(.s)')) d.addEventListener('toggle', () => { if (d.open) hydrate(d); });

  for (const f of figures) {
    const mine = units(f), big = $('#zoom');
    f.addEventListener('mouseenter', () => {
      clearHits();
      const sel = [];
      for (const s of statements) {
        if (shares(units(s), mine)) { addHit(s); if (strips.size) sel.push(...ids(s)); }
      }
      if (strips.size) { light(sel); say('This figure supports the highlighted statements.'); }
    });
    f.addEventListener('mouseleave', clear);
    $('.zoom', f)?.addEventListener('click', () => { const i = $('img', big), o = $('img', f); i.src = o.src; i.alt = o.alt; i.classList.add('fit'); big.showModal(); });
  }

  const zoom = $('#zoom'); zoom?.addEventListener('click', (e) => { if (e.target === zoom) zoom.close(); else if (e.target.tagName === 'IMG') e.target.classList.toggle('fit'); });

  for (const [k, strip] of strips) {
    const id = (x) => { loadData(); const d = docs.get(k), total = d.s.length, r = strip.getBoundingClientRect(); return d.s[Math.max(0, Math.min(total - 1, Math.floor((x - r.left) / r.width * total)))][0]; };
    strip.addEventListener('pointermove', (e) => { if (e.pointerType === 'mouse') read(id(e.clientX)); });
    strip.addEventListener('pointerleave', clear);
    strip.addEventListener('click', (e) => { const i = id(e.clientX), s = statements.find((x) => ids(x).includes(i)); pinned = () => read(i); read(i); if (s) { clearHits(); addHit(s); s.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); } });
    strip.addEventListener('keydown', (e) => {
      const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key]; if (!step) return;
      e.preventDefault(); loadData(); const d = docs.get(k), total = d.s.length;
      const i = d.s[Math.max(0, Math.min(total - 1, +strip.getAttribute('aria-valuenow') - 1 + step))][0]; pinned = () => read(i); read(i);
    });
  }

  // What was left out can be thousands of sentences, so build each list when it opens.
  for (const box of $$('.lo')) box.addEventListener('toggle', () => {
    if (!box.open || box.dataset.done) return;
    box.dataset.done = '1'; let last = null;
    loadData();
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
  if (pic) {
    const paths = $$('path.e', pic), boxes = $$('a.b', pic);
    for (const b of boxes) {
      const n = b.dataset.n;
      const set = (on) => {
        pic.classList.toggle('on', on);
        const linked = new Set(on ? [n] : []);
        for (const p of paths) {
          const hi = on && (p.dataset.a === n || p.dataset.b === n);
          p.classList.toggle('hi', hi);
          if (hi) { linked.add(p.dataset.a); linked.add(p.dataset.b); }
        }
        for (const o of boxes) o.classList.toggle('hi', linked.has(o.dataset.n));
      };
      for (const x of ['mouseenter', 'focus']) b.addEventListener(x, () => set(true));
      for (const x of ['mouseleave', 'blur']) b.addEventListener(x, () => set(false));
    }
  }

  const toc = $('.toc details'), hideBtn = $('.toc-hide'), showBtn = $('.toc-show');
  if (toc) {
    const wide = matchMedia('(min-width:76rem)'), setOpen = () => { toc.open = wide.matches; };
    setOpen(); wide.addEventListener('change', setOpen);

    const setHidden = (off) => {
      document.body.classList.toggle('toc-off', off);
      if (showBtn) { showBtn.hidden = !off; showBtn.setAttribute('aria-expanded', String(!off)); }
      if (hideBtn) hideBtn.setAttribute('aria-expanded', String(!off));
      try { localStorage.setItem('skimproof.toc', off ? 'off' : 'on'); } catch {}
    };
    try { if (localStorage.getItem('skimproof.toc') === 'off') setHidden(true); } catch {}
    hideBtn?.addEventListener('click', () => setHidden(true));
    showBtn?.addEventListener('click', () => setHidden(false));

    const links = new Map($$('.toc a').map((a) => [a.getAttribute('href').slice(1), a]));
    const spots = [...links.keys()].map((i) => document.getElementById(i)).filter(Boolean);
    let currentId = '', currentLink = null;
    const activeLis = new Set();
    const setActive = (id) => {
      if (!id || id === currentId) return;
      currentId = id;
      if (currentLink) currentLink.classList.remove('now');
      for (const li of activeLis) li.classList.remove('here');
      activeLis.clear();
      currentLink = links.get(id) || null;
      if (!currentLink) return;
      currentLink.classList.add('now');
      let li = currentLink.parentElement;
      while (li) { li.classList.add('here'); activeLis.add(li); li = li.parentElement.closest('li'); }
    };
    if (spots.length) {
      setActive(spots[0].id);
      if ('IntersectionObserver' in window) {
        const io = new IntersectionObserver((entries) => {
          for (const e of entries) if (e.isIntersecting) setActive(e.target.id);
        }, { rootMargin: '-10% 0px -78% 0px', threshold: 0 });
        for (const s of spots) io.observe(s);
      }
    }
    for (const a of links.values()) a.addEventListener('click', () => { setActive(a.getAttribute('href').slice(1)); if (!wide.matches) toc.open = false; });
  }
})();
