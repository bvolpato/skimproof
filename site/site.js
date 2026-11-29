(async () => {
  const root = document.querySelector('.galley');
  if (!root) return;
  const data = await (await fetch('galley.json')).json();
  const src = root.querySelector('.src'), brf = root.querySelector('.brf'), lines = root.querySelector('svg');
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text) n.textContent = text; return n; };
  const nodes = new Map();
  const figs = (id) => { for (const f of data.figures.filter((x) => x.after === id)) { const i = el('img', f.use === 'drop' ? 'drop' : ''); i.src = f.src; i.alt = `Source figure ${f.id}`; i.loading = 'lazy'; nodes.set(f.id, i); src.append(i); } };
  let p = null;
  for (const s of data.source) {
    if (s.k === 'heading') { src.append(el('p', 'h', s.t)); p = null; figs(s.id); continue; }
    if (!p || s.k !== 'para') { p = el('p'); src.append(p); }
    const span = el('span', s.tier, s.k === 'code' ? '' : s.t + ' ');
    if (s.k === 'code') span.append(el('code', '', s.t));
    span.title = s.tier ? `${s.id}: kept (${s.tier})` : `${s.id}: written off`;
    nodes.set(s.id, span); p.append(span);
    const placed = data.figures.some((f) => f.after === s.id);
    if (placed) { figs(s.id); p = null; }
  }
  const clear = () => { lines.replaceChildren(); root.querySelectorAll('.on').forEach((n) => n.classList.remove('on')); };
  const show = (btn, ids) => {
    clear(); btn.classList.add('on');
    const box = root.getBoundingClientRect(), b = btn.getBoundingClientRect();
    lines.setAttribute('viewBox', `0 0 ${box.width} ${box.height}`);
    for (const id of ids) {
      const n = nodes.get(id); if (!n) continue;
      n.classList.add('on');
      const r = n.getBoundingClientRect();
      const x1 = r.right - box.left + 4, y1 = r.top + r.height / 2 - box.top, x2 = b.left - box.left - 2, y2 = b.top + b.height / 2 - box.top, m = (x1 + x2) / 2;
      const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      path.setAttribute('d', `M${x1},${y1} C${m},${y1} ${m},${y2} ${x2},${y2}`);
      path.setAttribute('fill', 'none'); path.setAttribute('stroke', 'currentColor'); path.setAttribute('stroke-width', '1.5');
      path.style.color = getComputedStyle(root).getPropertyValue(btn.classList.contains('limit') ? '--limit' : '--keep');
      lines.append(path);
    }
  };
  let first = null;
  for (const r of data.brief) {
    if (r.k === 'h') { if (!/check yourself/i.test(r.t)) brf.append(el('div', 'h', r.t)); continue; }
    const b = el('button', r.limit ? 'limit' : '', r.t); b.type = 'button';
    const ids = [...r.s, ...r.f];
    b.addEventListener('mouseenter', () => show(b, ids)); b.addEventListener('focus', () => show(b, ids)); b.addEventListener('click', () => show(b, ids));
    brf.append(b); first ??= [b, ids];
  }
  if (first) { await Promise.all([...src.querySelectorAll('img')].map((i) => { i.loading = 'eager'; return i.decode().catch(() => {}); })); show(...first); }
})();
