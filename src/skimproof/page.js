// Runs inside the captured page. Two phases: tag() finds visuals, swap() replaces them with placeholders.
(() => {
  const words = (s) => (s || '').trim().split(/\s+/).filter(Boolean).length;
  const visible = (e) => {
    const r = e.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return false;
    const c = getComputedStyle(e);
    return c.visibility !== 'hidden' && c.display !== 'none';
  };
  const proseWords = (root) =>
    [...root.querySelectorAll('p,li')].filter(visible).reduce((n, e) => n + words(e.innerText), 0);

  function pickRoot() {
    const cands = [...document.querySelectorAll('article,main,[role=main],.markdown-body')].filter(visible);
    let best = document.body, score = 0;
    for (const c of cands) {
      const n = proseWords(c);
      // Prefer the tighter container when it holds nearly all of the prose.
      if (n > score * 1.15 || (best.contains(c) && best !== document.body && n >= score * 0.85)) { best = c; score = Math.max(n, 1); }
    }
    if (score < 40) best = document.body;
    return best;
  }

  function captionOf(e) {
    const fig = e.closest('figure');
    const cap = fig && [...fig.querySelectorAll('figcaption')].map((x) => x.innerText.trim()).find(Boolean);
    if (cap) return cap;
    for (const attr of ['aria-describedby']) {
      const id = e.getAttribute(attr);
      const t = id && document.getElementById(id);
      if (t) return t.innerText.trim();
    }
    const next = (fig || e).nextElementSibling;
    if (next && /caption/i.test(next.className || '') && words(next.innerText) < 80) return next.innerText.trim();
    return '';
  }

  function svgLabel(e) {
    const own = e.getAttribute('aria-label') || '';
    const ids = (e.getAttribute('aria-labelledby') || '').split(/\s+/).filter(Boolean);
    const ref = ids.map((i) => document.getElementById(i)?.textContent || '').join(' ').trim();
    const title = e.querySelector(':scope > title')?.textContent || '';
    const desc = e.querySelector(':scope > desc')?.textContent || '';
    return [own || ref, title, desc].filter(Boolean).join(' ').replace(/\s+/g, ' ').trim();
  }

  // How much text is visible now, weighted by opacity. A frame that fades out scores lower than the full one.
  function svgWeight(e) {
    const opacity = (n) => { let o = 1; for (let x = n; x && x !== e.parentElement; x = x.parentElement) o *= parseFloat(getComputedStyle(x).opacity || '1'); return o; };
    return [...e.querySelectorAll('text')].filter((t) => getComputedStyle(t).display !== 'none').reduce((n, t) => n + t.textContent.trim().length * opacity(t), 0);
  }

  // A chart legend is often HTML beside the drawing. Capture the smallest wrapper that adds only short text.
  function withLegend(e) {
    const base = e.getBoundingClientRect();
    let best = e;
    for (let p = e.parentElement; p && p !== document.body; p = p.parentElement) {
      const r = p.getBoundingClientRect();
      if (r.width * r.height > base.width * base.height * 1.7 || words(p.innerText) > words(e.textContent) + 40 || p.querySelectorAll('[data-skimproof]').length > 1) break;
      best = p;
    }
    if (best !== e) best.setAttribute('data-skimproof-frame', e.getAttribute('data-skimproof'));
    return best !== e;
  }

  // SVG text that is actually visible now, in document order.
  function svgText(e) {
    const opacity = (n) => { let o = 1; for (let x = n; x && x !== e.parentElement; x = x.parentElement) o *= parseFloat(getComputedStyle(x).opacity || '1'); return o; };
    return [...e.querySelectorAll('text')].filter((t) => getComputedStyle(t).visibility !== 'hidden' && getComputedStyle(t).display !== 'none' && opacity(t) > 0.2)
      .map((t) => t.textContent.replace(/\s+/g, ' ').trim()).filter(Boolean);
  }

  function tag() {
    for (const d of document.querySelectorAll('details')) d.open = true;
    const root = pickRoot();
    root.setAttribute('data-skimproof-root', '');
    const out = [], seen = new Set();
    let small = 0, hidden = 0, dup = 0;
    const chrome = 'nav,header nav,footer,[role=navigation],[aria-hidden=true] nav,button,[role=dialog]';
    for (const e of root.querySelectorAll('img,svg,video,canvas,iframe,object')) {
      if (e.parentElement?.closest('svg,video')) continue;
      if (e.closest('nav,footer,[role=navigation]')) continue;
      if (!visible(e)) { hidden++; e.setAttribute('data-skimproof-hidden', ''); continue; }
      const r = e.getBoundingClientRect();
      // A very wide diagram is only a few pixels high on the page, and it is not an icon.
      const strip = r.width >= 400 && (e.naturalHeight || 0) >= 150;
      if (r.width < 100 || (r.height < 60 && !strip)) { small++; continue; }
      const src = e.currentSrc || e.src || e.data || e.querySelector('source')?.src || '';
      const key = src ? src.split('?')[0] : '';
      if (key && seen.has(key)) { dup++; e.setAttribute('data-skimproof-hidden', ''); continue; }
      if (key) seen.add(key);
      const id = 'f' + String(out.length + 1).padStart(2, '0');
      e.setAttribute('data-skimproof', id);
      out.push({
        id, tag: e.tagName.toLowerCase(), src, poster: e.poster || '',
        original: e.closest('a[href]')?.href || '',
        alt: e.getAttribute('alt') ?? null, label: e.tagName.toLowerCase() === 'svg' ? svgLabel(e) : (e.getAttribute('aria-label') || ''),
        title: e.getAttribute('title') || '', caption: captionOf(e),
        width: Math.round(r.width), height: Math.round(r.height), natural: [e.naturalWidth || e.videoWidth || 0, e.naturalHeight || e.videoHeight || 0],
        top: Math.round(r.top + scrollY), ariaHidden: e.getAttribute('aria-hidden') === 'true', role: e.getAttribute('role') || '',
        markup: e.tagName.toLowerCase() === 'svg' ? e.outerHTML.slice(0, 2_000_000) : '',
      });
    }
    const meta = (...names) => names.map((n) => document.querySelector(`meta[name="${n}"],meta[property="${n}"]`)?.content || '').find(Boolean) || '';
    const when = meta('last-modified', 'article:modified_time', 'article:published_time').slice(0, 10);
    return { figures: out, skipped: { small, hidden, duplicate: dup }, title: document.title, canonical: document.querySelector('link[rel="canonical"][href^="http"]')?.getAttribute('href') || '', group: meta('group'), updated: /^\d{4}-\d\d-\d\d$/.test(when) ? when : '', lang: document.documentElement.lang || '', url: location.href };
  }

  // Remove sticky headers, banners, and dialogs that would cover a figure in a screenshot.
  function uncover() {
    for (const e of document.querySelectorAll('body *')) {
      const p = getComputedStyle(e).position;
      if ((p === 'fixed' || p === 'sticky') && !e.querySelector('[data-skimproof]') && !e.closest('[data-skimproof]')) e.style.setProperty('visibility', 'hidden', 'important');
    }
  }

  function animations() {
    return document.getAnimations().filter((a) => a.effect?.target?.closest?.('[data-skimproof],svg')).length;
  }

  // Put every finite or looping animation at a fraction of its cycle.
  function seek(f) {
    for (const a of document.getAnimations()) {
      try { const t = a.effect.getComputedTiming(); a.pause(); a.currentTime = (t.delay || 0) + t.duration * f; } catch (_) { /* unsupported timeline */ }
    }
    for (const s of document.querySelectorAll('svg')) {
      let m = 0;
      for (const a of s.querySelectorAll('animate,set,animateTransform,animateMotion')) {
        const q = (a.getAttribute('dur') || '').match(/^([\d.]+)(ms|s)?$/);
        if (q) m = Math.max(m, parseFloat(q[1]) * (q[2] === 'ms' ? 0.001 : 1));
      }
      if (m && s.pauseAnimations) { s.pauseAnimations(); s.setCurrentTime(m * f); }
    }
  }

  function swap() {
    for (const e of document.querySelectorAll('[data-skimproof-hidden]')) e.remove();
    // Hidden copies of visible text (mobile variants) would count twice. Hidden tabs with other text stay.
    const root = document.querySelector('[data-skimproof-root]') || document.body;
    const squash = (t) => t.replace(/\s+/g, ' ').trim();
    const shown = squash(root.innerText);
    for (const e of root.querySelectorAll('*')) {
      if (!e.isConnected || getComputedStyle(e).display !== 'none' || /^(SCRIPT|STYLE|TEMPLATE)$/.test(e.tagName)) continue;
      const t = squash(e.textContent);
      if (words(t) >= 8 && shown.includes(t)) e.remove();
    }
    for (const e of document.querySelectorAll('[data-skimproof]')) {
      const id = e.getAttribute('data-skimproof');
      const p = document.createElement('p');
      const img = document.createElement('img');
      img.src = 'https://skimproof.invalid/' + id;
      img.alt = id;
      img.style.cssText = 'display:block;width:10px;height:10px';
      p.append(img);
      const host = e.closest('picture') || e;
      // A figure inside a link would become a linked image. Keep the image, drop the link.
      const link = host.closest('a[href]');
      (link && words(link.innerText) === 0 ? link : host).replaceWith(p);
    }
    // A "top" or permalink mark in a heading is not part of its text.
    for (const a of document.querySelectorAll('h1 a[href*="#"],h2 a[href*="#"],h3 a[href*="#"],h4 a[href*="#"]')) if (/^(top|back to top|¶|#|§|🔗|link|permalink)$/i.test(a.textContent.trim())) a.remove();
    // Line-number gutters merge into code text and corrupt numbers.
    for (const pre of document.querySelectorAll('pre')) {
      for (const n of pre.querySelectorAll('*')) {
        const c = (n.className && n.className.baseVal === undefined ? n.className : '') + '';
        const t = n.textContent.trim();
        if (/^\d{1,5}$/.test(t) && (/(line-?(number|num|no)|lineno|gutter|\bln\b)/i.test(c) || n.hasAttribute('data-line-number') || getComputedStyle(n).userSelect === 'none')) n.remove();
      }
    }
    for (const t of document.querySelectorAll('table')) {
      for (const td of t.querySelectorAll('td.lineno,td.blob-num,td[data-line-number]')) td.remove();
    }
  }

  async function extract() {
    const root = document.querySelector('[data-skimproof-root]') || document.body;
    const C = globalThis.CopyAsMarkdown || CopyAsMarkdown;
    const generic = C.cleanMarkdown(C.domToMarkdown(root));
    let site = '', name = '';
    try {
      const m = C.createExtractorMatcher({ extractors: await C.loadAllExtractors() }).match({ url: location.href, document });
      if (m) { name = m.name; site = await m.extract(); }
    } catch (err) { name = name ? name + ' (failed: ' + String(err).slice(0, 80) + ')' : ''; }
    return { generic, site, name };
  }

  globalThis.__skimproof = { tag, uncover, seek, animations, swap, extract, svgText, svgWeight, withLegend };
})();
