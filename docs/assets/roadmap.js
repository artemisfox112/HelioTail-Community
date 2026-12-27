// The links and articles work as an ordinary document without JavaScript.
(() => {
  const section = document.getElementById('roadmap');
  if (!section) return;
  const garden = section.querySelector('.rm-garden');
  const rail = garden.querySelector('.rm-rail');
  const tabs = Array.from(rail.querySelectorAll('a'));
  const panels = tabs.map(link => document.getElementById(link.hash.slice(1)));
  const buds = tabs.map(link => garden.querySelector('[data-bud="' + link.id.slice(4) + '"]'));
  const current = tabs.findIndex(link => link.hasAttribute('data-default'));
  if (!panels.every(Boolean) || !buds.every(Boolean) || current < 0) return;

  const actions = section.querySelector('.rm-actions');
  const previous = actions.querySelector('.rm-prev');
  const forward = actions.querySelector('.rm-next');
  const stage = section.querySelector('.rm-stage');
  const wrap = i => (i + tabs.length) % tabs.length;
  let selected = current;

  function select(index, input) {
    selected = index;
    tabs.forEach((tab, i) => {
      const active = i === index;
      tab.setAttribute('aria-selected', String(active));
      tab.tabIndex = active ? 0 : -1;
      panels[i].setAttribute('aria-hidden', String(!active));
      buds[i].classList.toggle('is-open', active);
    });
    const next = wrap(index + 1);
    forward.querySelector('span').textContent = next === 0
      ? forward.dataset.again
      : forward.dataset.next + ' · ' + tabs[next].querySelector('span').firstChild.textContent;
    if (input) {
      // Preserve the selected version in the URL and when changing languages.
      history.replaceState(history.state, '', tabs[index].hash);
      if (input === 'tab') tabs[index].focus({preventScroll: true});
    }
  }

  rail.setAttribute('role', 'tablist');
  rail.setAttribute('aria-labelledby', 'roadmap-heading');
  tabs.forEach((tab, i) => {
    tab.setAttribute('role', 'tab');
    tab.setAttribute('aria-controls', panels[i].id);
    panels[i].setAttribute('role', 'tabpanel');
    panels[i].setAttribute('aria-labelledby', tab.id);
    panels[i].tabIndex = 0;
    // Hover lights the branch without changing the open panel or its URL.
    tab.addEventListener('pointerenter', event => {
      if (event.pointerType === 'mouse') buds[i].classList.add('is-lit');
    });
    tab.addEventListener('pointerleave', () => buds[i].classList.remove('is-lit'));
    tab.addEventListener('click', event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      select(i, 'tab');
    });
    tab.addEventListener('keydown', event => {
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      let next;
      switch (event.key) {
        case 'Home': next = 0; break;
        case 'End': next = tabs.length - 1; break;
        case 'ArrowDown':
        case 'ArrowLeft': next = wrap(i - 1); break;
        case 'ArrowUp':
        case 'ArrowRight': next = wrap(i + 1); break;
        case ' ': next = i; break;
        default: return;
      }
      event.preventDefault();
      select(next, 'tab');
    });
  });
  stage.setAttribute('aria-live', 'polite');
  previous.addEventListener('click', () => select(wrap(selected - 1), 'step'));
  forward.addEventListener('click', () => select(wrap(selected + 1), 'step'));
  actions.hidden = false;

  function followLink() {
    const index = tabs.findIndex(tab => tab.hash === location.hash);
    if (index >= 0) {
      select(index);
      section.scrollIntoView({behavior: 'instant', block: 'start'});
    } else if (location.hash === '#roadmap') {
      select(current);
    }
  }
  select(current);
  window.addEventListener('hashchange', followLink);
  if (tabs.some(tab => tab.hash === location.hash)) {
    const initialHash = location.hash;
    window.addEventListener('load', () => {
      // Native fragment scrolling happens after load in some browsers.
      // Align the whole tree once the page and its fonts have settled.
      requestAnimationFrame(() => {
        if (initialHash === location.hash) followLink();
      });
    }, {once: true});
  }
  followLink();

  const root = garden.querySelector('.rm-root');
  const motion = matchMedia('(prefers-reduced-motion: no-preference)');
  const lastTab = tabs[tabs.length - 1];
  lastTab.addEventListener('animationend', event => {
    if (event.target === lastTab && event.animationName === 'rm-bloom') {
      garden.classList.remove('rm-growing');
    }
  });
  function grow() {
    if (!motion.matches) return;
    garden.classList.remove('rm-growing');
    // Restart a running intro only on an explicit replay.
    void garden.offsetWidth;
    garden.classList.add('rm-growing');
  }
  root.addEventListener('click', grow);
  function setMotion() {
    root.disabled = !motion.matches;
    root.title = motion.matches ? root.getAttribute('aria-label') : '';
    if (!motion.matches) garden.classList.remove('rm-growing');
  }
  setMotion();
  motion.addEventListener('change', setMotion);
  if ('IntersectionObserver' in window) {
    const observer = new IntersectionObserver(entries => {
      if (!entries.some(entry => entry.isIntersecting)) return;
      observer.disconnect();
      grow();
    }, {threshold: 0.2});
    observer.observe(garden);
  }
})();
