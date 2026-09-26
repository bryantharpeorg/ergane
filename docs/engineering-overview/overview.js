(() => {
  const root = document.documentElement;
  const toggle = document.querySelector('.theme-toggle');
  const preference = window.matchMedia('(prefers-color-scheme: light)');
  let explicitChoice = false;
  try { explicitChoice = !!localStorage.getItem('ergane-overview-theme'); } catch {}
  function labelTheme() {
    const light = root.dataset.theme === 'light';
    toggle.querySelector('span').textContent = light ? 'Dark mode' : 'Light mode';
    toggle.setAttribute('aria-label', light ? 'Switch to dark mode' : 'Switch to light mode');
  }
  labelTheme();
  toggle.addEventListener('click', () => {
    root.dataset.theme = root.dataset.theme === 'light' ? 'dark' : 'light';
    explicitChoice = true;
    try { localStorage.setItem('ergane-overview-theme', root.dataset.theme); } catch {}
    labelTheme();
  });
  preference.addEventListener('change', event => {
    if (!explicitChoice) { root.dataset.theme = event.matches ? 'light' : 'dark'; labelTheme(); }
  });
  document.querySelectorAll('.mobile-nav a').forEach(link => link.addEventListener('click', () => {
    document.querySelector('.mobile-nav').open = false;
  }));
  const navLinks = [...document.querySelectorAll('.contents a')];
  const headings = [...document.querySelectorAll('main h2, .deep-dive h3')];
  let pending = false;
  function updateLocation() {
    let current = headings[0];
    headings.forEach(heading => { if (heading.getBoundingClientRect().top < 160) current = heading; });
    navLinks.forEach(link => {
      if (link.hash === '#' + current.id) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    });
    pending = false;
  }
  window.addEventListener('scroll', () => {
    if (!pending) { pending = true; requestAnimationFrame(updateLocation); }
  }, {passive:true});
  updateLocation();
  const dialog = document.querySelector('dialog');
  const dialogBody = dialog.querySelector('.dialog-body');
  document.querySelectorAll('.expand').forEach(button => button.addEventListener('click', () => {
    const svg = button.closest('figure').querySelector('svg').cloneNode(true);
    const ids = new Map([...svg.querySelectorAll('[id]')].map(el => [el.id, 'expanded-' + el.id]));
    svg.querySelectorAll('*').forEach(el => {
      if (el.id) el.id = ids.get(el.id);
      for (const attribute of [...el.attributes]) {
        let value = attribute.value;
        ids.forEach((replacement, id) => { value = value.replaceAll('url(#' + id + ')', 'url(#' + replacement + ')'); });
        if (attribute.name === 'aria-labelledby') value = value.split(' ').map(id => ids.get(id) || id).join(' ');
        el.setAttribute(attribute.name, value);
      }
    });
    svg.setAttribute('aria-labelledby', svg.getAttribute('aria-labelledby').split(' ').map(id => ids.get(id) || id).join(' '));
    dialogBody.replaceChildren(svg);
    dialog.showModal();
  }));
  dialog.querySelector('button').addEventListener('click', () => dialog.close());
  dialog.addEventListener('click', event => { if (event.target === dialog) dialog.close(); });
  dialog.addEventListener('close', () => dialogBody.replaceChildren());
})();
