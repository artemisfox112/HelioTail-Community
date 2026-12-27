// The links and articles work as an ordinary document without JavaScript.
(() => {
  const section = document.getElementById('roadmap');
  if (!section) return;
  const rail = section.querySelector('.rm-rail');
  const tabs = Array.from(rail.querySelectorAll('a'));
  const panels = tabs.map(link => document.getElementById(link.hash.slice(1)));
  const current = tabs.findIndex(link => link.hasAttribute('data-default'));
  if (!panels.every(Boolean) || current < 0) return;

  function select(index, fromUser = false) {
    tabs.forEach((tab, i) => {
      const active = i === index;
      tab.setAttribute('aria-selected', String(active));
      tab.tabIndex = active ? 0 : -1;
      panels[i].setAttribute('aria-hidden', String(!active));
    });
    if (fromUser) {
      // Keep the stage in the shareable URL and the site's language switcher.
      history.replaceState(history.state, '', tabs[index].hash);
      tabs[index].focus({preventScroll: true});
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
    tab.addEventListener('click', event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      select(i, true);
    });
    tab.addEventListener('keydown', event => {
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      let next;
      switch (event.key) {
        case 'Home': next = 0; break;
        case 'End': next = tabs.length - 1; break;
        case 'ArrowLeft': next = (i + tabs.length - 1) % tabs.length; break;
        case 'ArrowRight': next = (i + 1) % tabs.length; break;
        case ' ': next = i; break;
        default: return;
      }
      event.preventDefault();
      select(next, true);
    });
  });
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
  // Only restore a deep link while loading. Never scroll back after a visitor clicks a tab.
  if (tabs.some(tab => tab.hash === location.hash)) {
    const initialHash = location.hash;
    window.addEventListener('load', () => {
      if (initialHash === location.hash) followLink();
    }, {once: true});
  }
  followLink();
})();
