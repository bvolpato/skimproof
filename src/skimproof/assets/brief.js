(() => {
  const strip = document.querySelector('.strip');
  const ticks = new Map([...(strip?.children || [])].map((t) => [t.dataset.s, t]));
  const light = (ids, on) => (ids || '').split(' ').forEach((i) => ticks.get(i)?.classList.toggle('lit', on));
  const units = (e) => new Set((e.dataset.u || '').split(' ').filter(Boolean));
  const sentences = [...document.querySelectorAll('details.s')], figures = [...document.querySelectorAll('figure[data-u]')];
  const shares = (a, b) => [...a].some((x) => b.has(x));
  for (const s of sentences) {
    const mine = units(s);
    const set = (on) => { light(s.dataset.s, on); for (const f of figures) if (shares(units(f), mine)) f.classList.toggle('hit', on); };
    s.addEventListener('mouseenter', () => set(true)); s.addEventListener('mouseleave', () => set(false));
    s.addEventListener('focusin', () => set(true)); s.addEventListener('focusout', () => set(false));
  }
  for (const f of figures) {
    const mine = units(f);
    const set = (on) => { for (const s of sentences) if (shares(units(s), mine)) { s.classList.toggle('hit', on); light(s.dataset.s, on); } };
    f.addEventListener('mouseenter', () => set(true)); f.addEventListener('mouseleave', () => set(false));
  }
})();
