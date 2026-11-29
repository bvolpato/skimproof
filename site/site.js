(async () => {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
  const svg = (tag, attrs) => { const n = document.createElementNS('http://www.w3.org/2000/svg', tag); for (const k in attrs) n.setAttribute(k, attrs[k]); return n; };
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;

  // Install tabs
  for (const t of $$('.tabs button')) t.addEventListener('click', () => {
    for (const o of $$('.tabs button')) o.setAttribute('aria-selected', String(o === t));
    for (const p of $$('[data-panel]')) p.hidden = p.dataset.panel !== t.dataset.tab;
  });
  $('.copy').addEventListener('click', async (e) => {
    const b = e.currentTarget, text = $('[data-panel]:not([hidden])').textContent;
    try { await navigator.clipboard.writeText(text); b.textContent = 'Copied'; } catch { b.textContent = 'Press ⌘C'; }
    setTimeout(() => { b.textContent = 'Copy'; }, 1500);
  });

  const data = await (await fetch('data.json')).json();

  // Hero: one bar for each sentence of a real document. The bird flies along the lines and marks what the brief rests on.
  (() => {
    const root = $('.map svg'), W = 520, gap = 4, lh = 11.6, scale = .4, tip = [118, 99]; let x = 0, y = 46; const lines = [];
    for (const [words, keep] of data.map.bars) {
      const w = Math.max(5, words * 1.75);
      if (x + w > W) { x = 0; y += lh; }
      const r = svg('rect', { x, y, width: w, height: 5, rx: 2.5, class: 'b' + (keep ? ' k' : '') });
      root.append(r);
      if (keep) { if (lines.at(-1)?.y !== y) lines.push({ y, bars: [] }); lines.at(-1).bars.push({ r, x1: x, x2: x + w }); }
      x += w + gap;
    }
    root.setAttribute('viewBox', `0 0 ${W} ${Math.ceil(y + 14)}`);
    const n = data.map.stats;
    $('.map .count').textContent = `${n.source_words.toLocaleString('en')} words to ${n.brief_words}. The brief rests on ${data.map.kept} of ${data.map.bars.length} sentences of omnisession's architecture document.`;
    const bird = svg('g', { class: 'bird' });
    const part = (d, cls, parent = bird) => parent.append(svg('path', { d, class: cls }));
    const body = svg('g', {}), far = svg('g', { class: 'wing' }), near = svg('g', { class: 'wing' });
    part('M63 57C65 37 74 20 92 9C93 32 88 49 78 61Z', 'far', far); part('M73 65C64 41 43 21 9 13C18 37 31 57 51 70Z', 'ink', near);
    body.append(far, near);
    part('M3 69L24 67.5C39 59.5 57 54 75 54.5C87 55 96 59.5 97.500 67C98 71.5 94.500 75 89 76.5C68 82.5 44 81 24 73.5L5 78.5L13 73.2Z', 'ink', body);
    part('M27 74.3C46 81.3 69 82.3 89 76.5C93.5 75.2 96.8 72.8 97.5 69.5C80 73.5 50 77 27 74.3Z', 'belly', body);
    body.append(svg('circle', { cx: 88, cy: 63.8, r: 2.6, class: 'eye' }));
    part('M96.8 70.5C106 75 113.5 84.5 118 99C108.5 90.5 100.5 82.5 91.5 76Z', 'bill', body); part('M96.6 63.2C104.5 65.3 111.5 69.8 116 76.5C108.5 75 102 73.5 97.2 71Z', 'bill', body);
    bird.append(body); root.append(bird);
    const put = (px, py, tilt = 0) => bird.setAttribute('transform', `translate(${px - tip[0] * scale} ${py - tip[1] * scale}) scale(${scale}) rotate(${tilt} ${tip[0]} ${tip[1]})`);
    const all = lines.flatMap((l) => l.bars); let run = 0;
    const rest = () => { const l = lines.at(-1), e = l.bars.at(-1); bird.classList.add('rest'); bird.style.opacity = 1; put(e.x2, l.y); };
    const play = () => {
      const me = ++run; all.forEach((k) => k.r.classList.remove('on')); bird.classList.remove('rest');
      if (calm) { all.forEach((k) => k.r.classList.add('on')); rest(); return; }
      // Each pass covers the part of a line that has kept sentences, and a little before and after it.
      const speed = .62; let t = 0;
      const legs = lines.map((l) => { const x1 = Math.max(-6, l.bars[0].x1 - 46), x2 = Math.min(W + 8, l.bars.at(-1).x2 + 26), d = Math.max(170, (x2 - x1) / speed); const leg = { ...l, x1, x2, t0: t, d }; t += d + 60; return leg; });
      const t0 = performance.now();
      const tick = (now) => {
        if (me !== run) return;
        const at = now - t0, leg = legs.findLast((l) => at >= l.t0) || legs[0], f = Math.max(0, Math.min(1, (at - leg.t0) / leg.d)), px = leg.x1 + (leg.x2 - leg.x1) * f;
        bird.style.opacity = at > leg.t0 + leg.d || f > .97 ? 0 : 1;
        put(px, leg.y - 7 * Math.pow(Math.abs(2 * f - 1), 6), (2 * f - 1) ** 5 * -8);
        for (const l of legs) { if (l.t0 > at) break; for (const k of l.bars) if (l !== leg || px >= k.x1) k.r.classList.add('on'); }
        if (at < t) requestAnimationFrame(tick); else { all.forEach((k) => k.r.classList.add('on')); rest(); }
      };
      requestAnimationFrame(tick);
    };
    $('.replay').addEventListener('click', play); play();
  })();

  // Example: source, brief, and the threads between them.
  (() => {
    const ex = data.example, stage = $('.stage'), src = $('.src'), rows = $('.rows'), proof = $('.proof'), lines = $('.threads'), nodes = new Map();
    const s = ex.stats, facts = [[s.source_words, 'source words'], [s.brief_words, 'brief words'], [`${s.figure_use.inline} of ${s.figures}`, 'figures kept'], [`${s.supported} of ${s.pairs}`, 'sentences judged supported']];
    for (const [b, t] of facts) { const li = el('li'); li.append(el('b', '', b), ' ' + t); $('.facts').append(li); }
    const figure = (after) => { for (const f of ex.figures.filter((x) => x.after === after)) { const i = el('img', f.use === 'drop' ? 'drop' : ''); i.src = f.src; i.alt = f.use === 'drop' ? `Dropped figure: ${f.why}` : `Source figure ${f.id}`; i.title = f.why; nodes.set(f.id, i); src.append(i); } };
    let p = null;
    for (const q of ex.source) {
      if (q.k === 'heading') { src.append(el('p', 'h', q.t)); p = null; figure(q.id); continue; }
      if (!p || q.k !== 'para') { p = el('p'); src.append(p); }
      const n = el('span', q.off ? 'off' : '', q.k === 'code' ? null : q.t + ' ');
      if (q.k === 'code') n.append(el('code', '', q.t));
      if (q.off) { n.tabIndex = 0; n.addEventListener('mouseenter', () => cut(q)); n.addEventListener('focus', () => cut(q)); n.addEventListener('click', () => cut(q)); }
      nodes.set(q.id, n); p.append(n);
      if (ex.figures.some((f) => f.after === q.id)) { figure(q.id); p = null; }
    }
    const clear = () => { lines.replaceChildren(); $$('.on', stage).forEach((n) => { n.classList.remove('on'); if (n.tagName !== 'BUTTON') n.classList.remove('lim'); }); };
    function cut(q) { clear(); last = null; proof.replaceChildren(el('p', '', 'Not in the brief.'), (() => { const e = el('p'); e.append(el('q', '', q.t)); return e; })(), (() => { const e = el('p', '', `Reason: ${q.off.replace(/^(\w+):(\S)/, '$1: $2')} `); e.append(el('span', 'at', q.id)); return e; })()); }
    let last = null;
    function show(row, btn) {
      clear(); btn.classList.add('on'); last = [row, btn];
      const box = stage.getBoundingClientRect(), b = btn.getBoundingClientRect(), color = `var(--${row.limit ? 'limit' : 'keep'})`;
      lines.setAttribute('viewBox', `0 0 ${box.width} ${box.height}`);
      for (const id of new Set([...row.s, ...row.f])) {
        const n = nodes.get(id); if (!n) continue;
        n.classList.add('on'); if (row.limit) n.classList.add('lim');
        const rs = n.getClientRects(), r = rs[rs.length - 1] || n.getBoundingClientRect();
        const x1 = r.right - box.left + 5, y1 = r.top + r.height / 2 - box.top, x2 = b.left - box.left - 5, y2 = b.top + b.height / 2 - box.top, m = x1 + (x2 - x1) * .55;
        const path = svg('path', { d: `M${x1} ${y1} C${m} ${y1} ${m} ${y2} ${x2} ${y2}` }); path.style.stroke = color; lines.append(path);
        const dot = svg('circle', { cx: x1, cy: y1, r: 4 }); dot.style.fill = 'var(--dot)'; lines.append(dot);
      }
      const out = []; const head = el('p');
      if (row.verdict) { head.append(el('span', 'ok', row.verdict === 'SUPPORTED' ? 'Supported' : row.verdict), row.why ? `, says an independent reader: ${row.why}` : ', says an independent reader.'); out.push(head); }
      const seen = new Set();
      for (const x of row.proof) { if (seen.has(x.at + x.q)) continue; seen.add(x.at + x.q); const e = el('p'); e.append(x.u === 'figure' ? el('span', '', `Kept because: ${x.q} `) : el('q', '', x.q.length > 170 ? x.q.slice(0, 165) + '…' : x.q), ' ', el('span', 'at', x.at)); out.push(e); }
      proof.replaceChildren(...out);
    }
    let first = null;
    for (const r of ex.brief) {
      if (r.k === 'h') { if (!/check yourself/i.test(r.t)) rows.append(el('div', 'h', r.t)); continue; }
      const b = el('button', r.limit ? 'lim' : ''); b.type = 'button';
      if (r.k === 'c') b.append(el('code', '', r.t));
      else if (r.k === 'f') { b.classList.add('fig'); const i = el('img'); i.src = r.src; i.alt = ''; b.append(i, el('span', '', r.t)); }
      else b.textContent = r.t;
      for (const ev of ['mouseenter', 'focus', 'click']) b.addEventListener(ev, () => show(r, b));
      rows.append(b); if (!first && r.k === 's' && r.limit) first = [r, b];
    }
    Promise.all($$('img', stage).map((i) => i.decode().catch(() => {}))).then(() => first && show(...first));
    addEventListener('resize', () => last && show(...last));
  })();

  // Injected errors: the longest common start and end stay plain, the change is marked.
  (() => {
    const diff = (a, b) => { const A = a.split(/(\s+)/), B = b ? b.split(/(\s+)/) : []; let i = 0; while (i < Math.min(A.length, B.length) && A[i] === B[i]) i++; let j = 0; while (j < Math.min(A.length, B.length) - i && A[A.length - 1 - j] === B[B.length - 1 - j]) j++; return [A.slice(0, i).join(''), A.slice(i, A.length - j).join(''), B.slice(i, B.length - j).join(''), A.slice(A.length - j).join('')]; };
    for (const c of data.catches) {
      const card = el('article', 'card'), p = el('p'), [pre, gone, put, post] = diff(c.before, c.after);
      p.append(pre); if (gone.trim()) p.append(el('del', '', gone)); if (gone.trim() && put.trim()) p.append(' '); if (put.trim()) p.append(el('ins', '', put)); p.append(post);
      const out = el('div', 'out'); out.append(el('b', '', `ERROR ${c.code}`), ` ${c.where}: ${c.says}`);
      card.append(el('h3', '', c.title), p, out, el('div', 'how', c.by === 'script' ? 'Found by a script.' : 'No script can see this. The edit made the old verdict invalid, so the brief cannot ship until a fresh reader judges it.'));
      $('.cards').append(card);
    }
  })();
})();
