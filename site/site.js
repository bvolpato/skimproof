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

  // Hero: one bar for each sentence of a real document. The arc lands only on sentences the brief rests on.
  (() => {
    const root = $('.map svg'), W = 520, gap = 4, lh = 11.6; let x = 0, y = 34, block = null; const kept = [];
    for (const [words, keep, b] of data.map.bars) {
      const w = Math.max(5, words * 1.75);
      if (x + w > W) { x = 0; y += lh; }
      const r = svg('rect', { x, y, width: w, height: 5, rx: 2.5, class: 'b' + (keep ? ' k' : '') });
      root.append(r); if (keep) kept.push({ r, cx: x + w / 2, cy: y }); x += w + gap; block = b;
    }
    root.setAttribute('viewBox', `0 0 ${W} ${Math.ceil(y + 14)}`);
    const n = data.map.stats;
    $('.map .count').textContent = `${n.source_words.toLocaleString('en')} words to ${n.brief_words}. The brief rests on ${data.map.kept} of ${data.map.bars.length} sentences of omnisession's architecture document.`;
    const stone = svg('ellipse', { rx: 6.5, ry: 4.6, class: 'stone' });
    // Every third landing keeps the flight readable.
    const stops = kept.filter((_, i) => i % 3 === 0 || i === kept.length - 1);
    let run = 0;
    const play = () => {
      const me = ++run; $$('.hop', root).forEach((p) => p.remove()); kept.forEach((k) => k.r.classList.remove('on')); root.append(stone);
      if (calm) { kept.forEach((k) => k.r.classList.add('on')); stone.setAttribute('cx', kept.at(-1).cx); stone.setAttribute('cy', kept.at(-1).cy - 5); return; }
      const total = 5200, per = total / (stops.length - 1), t0 = performance.now(); let drawn = -1, lit = 0;
      const at = (i, f) => { const a = stops[i], b = stops[i + 1], h = 16 + Math.min(34, Math.abs(b.cx - a.cx) * .12); const mx = (a.cx + b.cx) / 2, my = Math.min(a.cy, b.cy) - h; const q = 1 - f; return [q * q * a.cx + 2 * q * f * mx + f * f * b.cx, q * q * a.cy + 2 * q * f * my + f * f * b.cy, mx, my]; };
      const tick = (now) => {
        if (me !== run) return;
        const p = Math.max(0, Math.min((now - t0) / per, stops.length - 1 - 1e-6)), i = Math.floor(p), [sx, sy] = at(i, p - i);
        stone.setAttribute('cx', sx); stone.setAttribute('cy', sy - 4);
        while (drawn < i) { drawn++; const [, , mx, my] = at(drawn, .5), a = stops[drawn], b = stops[drawn + 1]; const hop = svg('path', { d: `M${a.cx} ${a.cy} Q${mx} ${my} ${b.cx} ${b.cy}`, class: 'hop' }); root.insertBefore(hop, stone); }
        const limit = kept.indexOf(stops[i]); while (lit <= limit) kept[lit++].r.classList.add('on');
        if (now - t0 < total) requestAnimationFrame(tick); else { kept.forEach((k) => k.r.classList.add('on')); }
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

  // Results. One measure for each group of bars, one shared scale for each measure.
  (() => {
    const runs = { 1: [['One-shot', 77.2, 4.7], ['Rules only', 64.4, 2.1], ['Ledger first', 55.6, 0]], 2: [['One-shot', 76.7, 13.7], ['Draft, then prove', 76.7, 0, 'us']] };
    for (const f of $$('.chart')) {
      for (const [i, name, max, unit] of [[1, 'Questions answered, of 100', 100, ''], [2, 'Errors for 100 sentences', 15, '']]) {
        f.append(el('h4', '', name));
        for (const r of runs[f.dataset.run]) { const row = el('div', 'row' + (r[3] ? ' us' : '')); row.title = `${r[0]}: ${r[i]}${unit}`; const t = el('div', 'track'), bar = el('i'), v = el('em', '', r[i].toFixed(1)); bar.style.width = v.style.left = `${100 * r[i] / max}%`; t.append(bar, v); row.append(el('span', '', r[0]), t); f.append(row); }
      }
    }
  })();
})();
