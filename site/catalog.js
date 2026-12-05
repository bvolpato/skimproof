(async () => {
  const $ = (s, r = document) => r.querySelector(s);
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };

  const fmtLoc = (n) => {
    if (!n) return '';
    if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M LOC`;
    if (n >= 10_000) return `${Math.round(n / 1_000)}k LOC`;
    if (n >= 1_000) return `${(n / 1_000).toFixed(1)}k LOC`;
    return `${n} LOC`;
  };

  const buildCard = (item) => {
    const card = el('article', 'cat-card');
    const link = el('a', 'cat-card-link');
    link.href = item.page;

    const thumb = el('div', 'cat-thumb');
    const pic = document.createElement('picture');
    if (item.preview_dark) {
      const src = document.createElement('source');
      src.media = '(prefers-color-scheme: dark)';
      src.srcset = item.preview_dark;
      pic.append(src);
    }
    const img = document.createElement('img');
    img.src = item.preview;
    img.alt = `Preview of the ${item.title} skimproof brief`;
    img.loading = 'lazy';
    img.width = 960;
    img.height = 635;
    pic.append(img);
    thumb.append(pic);

    const body = el('div', 'cat-body');
    const head = el('div', 'cat-head');
    head.append(el('span', 'cat-cat', item.category));
    if (item.stats?.verified) head.append(el('span', 'cat-badge ok', 'Verified'));
    else if (item.kind === 'document') head.append(el('span', 'cat-badge', 'Architecture docs'));

    const h3 = el('h3', '', item.title);
    const repo = el('div', 'cat-repo', item.repo || (item.url || '').replace(/^https?:\/\//, ''));
    const desc = el('p', 'cat-desc', item.tagline);

    const langs = el('div', 'cat-tags');
    for (const lg of (item.languages || []).slice(0, 4)) langs.append(el('span', 'cat-lang', lg));
    if (item.stats?.figures) {
      const f = item.stats.figures;
      langs.append(el('span', 'cat-lang fig', `${f} diagram${f === 1 ? '' : 's'}`));
    }

    const meta = el('div', 'cat-meta');
    const parts = [];
    if (item.stats?.lines) parts.push(fmtLoc(item.stats.lines));
    else if (item.stats?.source_words) parts.push(`${item.stats.source_words.toLocaleString('en')} source words`);
    if (item.stats?.reading_time) parts.push(item.stats.reading_time);
    if (item.stats?.commit) parts.push(`@${item.stats.commit.slice(0, 7)}`);
    meta.append(el('span', '', parts.join(' · ')), el('span', 'cat-go', 'Read brief →'));

    body.append(head, h3, repo, desc, langs, meta);
    link.append(thumb, body);
    card.append(link);
    return card;
  };

  let entries = [];
  try {
    entries = await (await fetch('catalog.json')).json();
  } catch {
    return;
  }

  // Homepage featured showcase
  const featuredRoot = $('#featured-catalog');
  if (featuredRoot) {
    const picks = entries.filter((e) => e.featured).slice(0, 6);
    const list = picks.length ? picks : entries.slice(0, 6);
    for (const item of list) featuredRoot.append(buildCard(item));
    const countEl = $('#catalog-total');
    if (countEl) countEl.textContent = String(entries.length);
  }

  // Dedicated catalog page
  const grid = $('#catalog-grid');
  if (!grid) return;

  const summary = $('#cat-summary');
  if (summary) {
    const totalLoc = entries.reduce((a, e) => a + (e.stats?.lines || 0), 0);
    const totalDiagrams = entries.reduce((a, e) => a + (e.stats?.figures || 0), 0);
    const langs = new Set(entries.flatMap((e) => e.languages || []));
    const facts = [
      [String(entries.length), 'published briefs'],
      [`${(totalLoc / 1_000_000).toFixed(1)}M+`, 'lines of source covered'],
      [String(totalDiagrams), 'verified diagrams & maps'],
      [String(langs.size), 'languages represented'],
    ];
    for (const [b, t] of facts) {
      const li = el('li');
      li.append(el('b', '', b), ' ' + t);
      summary.append(li);
    }
  }

  const params = new URLSearchParams(location.search);
  let activeCat = params.get('cat') || 'All';
  let activeLang = params.get('lang') || 'All';
  let query = params.get('q') || '';

  const search = $('#cat-search');
  if (search) search.value = query;

  const categories = ['All', ...new Set(entries.map((e) => e.category))];
  const langCounts = new Map();
  for (const e of entries) for (const l of e.languages || []) langCounts.set(l, (langCounts.get(l) || 0) + 1);
  const topLangs = ['All', ...[...langCounts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 8).map((x) => x[0])];

  const catWrap = $('#cat-categories');
  const langWrap = $('#cat-languages');
  const count = $('#cat-count');
  const empty = $('#cat-empty');
  const reset = $('#cat-reset');

  const syncUrl = () => {
    const next = new URLSearchParams();
    if (activeCat !== 'All') next.set('cat', activeCat);
    if (activeLang !== 'All') next.set('lang', activeLang);
    if (query.trim()) next.set('q', query.trim());
    const qs = next.toString();
    history.replaceState(null, '', qs ? `?${qs}` : location.pathname);
  };

  const renderChips = (wrap, values, current, onPick) => {
    wrap.replaceChildren();
    for (const v of values) {
      const btn = el('button', 'cat-chip' + (v === current ? ' on' : ''), v);
      btn.type = 'button';
      btn.setAttribute('aria-pressed', String(v === current));
      btn.addEventListener('click', () => onPick(v));
      wrap.append(btn);
    }
  };

  const render = () => {
    renderChips(catWrap, categories, activeCat, (v) => { activeCat = v; syncUrl(); render(); });
    renderChips(langWrap, topLangs, activeLang, (v) => { activeLang = v; syncUrl(); render(); });
    const q = query.trim().toLowerCase();
    const shown = entries.filter((item) => {
      if (activeCat !== 'All' && item.category !== activeCat) return false;
      if (activeLang !== 'All' && !(item.languages || []).includes(activeLang)) return false;
      if (!q) return true;
      const hay = [item.title, item.slug, item.repo, item.category, item.tagline, ...(item.languages || [])].join(' ').toLowerCase();
      return hay.includes(q);
    });
    grid.replaceChildren(...shown.map(buildCard));
    count.textContent = `Showing ${shown.length} of ${entries.length} briefs`;
    empty.hidden = shown.length > 0;
    reset.hidden = activeCat === 'All' && activeLang === 'All' && !q;
  };

  search?.addEventListener('input', (e) => { query = e.target.value; syncUrl(); render(); });
  reset?.addEventListener('click', () => {
    activeCat = 'All';
    activeLang = 'All';
    query = '';
    if (search) search.value = '';
    syncUrl();
    render();
  });

  render();
})();
