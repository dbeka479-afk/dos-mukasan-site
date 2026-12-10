'use strict';

const Nav = (function () {

  const nav       = document.getElementById('mainNav');
  const burger    = document.getElementById('navBurger');
  const mobileMenu = document.getElementById('navMobile');

  let menuOpen = false;

  function onScroll() {
    if (!nav) return;
    if (window.scrollY > 60) {
      nav.classList.add('scrolled');
    } else {
      nav.classList.remove('scrolled');
    }
  }

  function toggleMenu() {
    menuOpen = !menuOpen;

    if (burger) {
      burger.classList.toggle('open', menuOpen);
      burger.setAttribute('aria-expanded', String(menuOpen));
    }

    if (mobileMenu) {
      mobileMenu.classList.toggle('open', menuOpen);
    }

    document.body.style.overflow = menuOpen ? 'hidden' : '';
  }

  function bindMenuLinks() {
    if (!mobileMenu) return;
    mobileMenu.querySelectorAll('a').forEach(link => {
      link.addEventListener('click', () => {
        if (menuOpen) toggleMenu();
      });
    });
  }

  function onKeydown(e) {
    if (e.key === 'Escape' && menuOpen) toggleMenu();
  }

  function init() {
    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();

    if (burger) burger.addEventListener('click', toggleMenu);
    bindMenuLinks();
    document.addEventListener('keydown', onKeydown);
    window.matchMedia('(min-width: 1366px)').addEventListener('change', function(e) {
      if (e.matches && menuOpen) toggleMenu();
    });
  }

  return { init, toggleMenu };

})();

const Reveal = (function () {

  function init() {
    const elements = document.querySelectorAll('.reveal');
    if (!elements.length) return;

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry, i) => {
          if (entry.isIntersecting) {

            setTimeout(() => {
              entry.target.classList.add('visible');
            }, i * 80);
            observer.unobserve(entry.target);
          }
        });
      },
      {
        threshold: 0,
        rootMargin: '0px 0px -20px 0px',
      }
    );

    elements.forEach(el => observer.observe(el));
  }

  return { init };

})();

window.toggleNav = Nav.toggleMenu;

const Counters = (function () {

  function animateAll() {
    document.querySelectorAll('.stat__n[data-target]').forEach(el => {
      const target   = parseInt(el.dataset.target, 10);
      const duration = 2000;
      const start    = Date.now();

      (function update() {
        const elapsed  = Date.now() - start;
        const progress = Math.min(elapsed / duration, 1);

        const eased = 1 - Math.pow(1 - progress, 3);
        el.textContent = Math.round(target * eased);
        if (progress < 1) requestAnimationFrame(update);
      })();
    });
  }

  function init() {
    const statsBlock = document.querySelector('.stats');
    if (!statsBlock) return;

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting) {
          animateAll();
          observer.disconnect();
        }
      },
      { threshold: 0.3 }
    );
    observer.observe(statsBlock);
  }

  return { init };

})();

function initSmoothScroll() {
  document.querySelectorAll('a[href^="#"]').forEach(link => {
    link.addEventListener('click', (e) => {
      const target = document.querySelector(link.getAttribute('href'));
      if (!target) return;
      e.preventDefault();
      target.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  });
}

const SpaNav = (function () {

  const SKIP_PREFIXES = ['/admin/', '/media/', '/static/'];
  const SKIP_EXTS    = ['.pdf', '.mp3', '.zip', '.jpg', '.jpeg', '.png', '.gif', '.svg', '.webp'];

  let busy = false;
  let saveTimer = null;

  function saveScroll() {
    clearTimeout(saveTimer);
    history.replaceState(Object.assign({}, history.state, { scrollY: window.scrollY }), '', location.href);
  }

  function restoreScroll(y) {
    window.scrollTo({ top: y, left: 0, behavior: 'instant' });
  }

  function shouldSkip(href) {
    if (!href) return true;
    if (href.startsWith('#') || href.startsWith('mailto:') || href.startsWith('tel:')) return true;
    try {
      const url = new URL(href, location.href);
      if (url.origin !== location.origin) return true;
      const p = url.pathname;
      for (const prefix of SKIP_PREFIXES) { if (p.startsWith(prefix)) return true; }
      for (const ext   of SKIP_EXTS)    { if (p.endsWith(ext))       return true; }
      return false;
    } catch { return true; }
  }

  function updateActiveNav(pathname) {
    document.querySelectorAll('.nav__links a, #navMobile a').forEach(link => {
      const href = link.getAttribute('href');
      if (!href) return;
      const active = href === '/' ? pathname === '/' : pathname.startsWith(href);
      link.classList.toggle('active', active);
    });
  }

  function runPageScripts(doc) {
    doc.querySelectorAll('body script:not([src])').forEach(script => {
      const s = document.createElement('script');
      s.textContent = script.textContent;
      document.body.appendChild(s);
      s.remove();
    });
  }

  function reinit() {
    Reveal.init();
    Counters.init();
    initSmoothScroll();
    if (typeof window.gp_collectTracks === 'function') window.gp_collectTracks();
  }

  function navigate(href, push, scrollY) {
    if (busy) return;
    busy = true;
    clearTimeout(saveTimer);

    fetch(href, { headers: { 'X-SPA': '1' } })
      .then(r => { if (!r.ok) throw r; return r.text(); })
      .then(html => {
        if (push !== false) saveScroll();
        const doc     = new DOMParser().parseFromString(html, 'text/html');
        const newMain = doc.querySelector('main');
        const curMain = document.querySelector('main');
        if (newMain && curMain) curMain.innerHTML = newMain.innerHTML;

        document.querySelectorAll('head style').forEach(el => el.remove());
        doc.querySelectorAll('head style').forEach(style => {
          document.head.insertBefore(style.cloneNode(true), document.getElementById('responsiveStyles'));
        });

        document.title = doc.title;
        if (push !== false) history.pushState({ href }, '', href);

        const pathname = new URL(href, location.href).pathname;
        updateActiveNav(pathname);
        if (push === false) restoreScroll(scrollY || 0);
        else window.scrollTo(0, 0);

        runPageScripts(doc);
        reinit();
        busy = false;
      })
      .catch(() => { location.href = href; busy = false; });
  }

  function init() {
    history.scrollRestoration = 'manual';
    const savedY = history.state && history.state.scrollY;
    history.replaceState(Object.assign({}, history.state, { href: location.href }), '', location.href);
    if (savedY) restoreScroll(savedY);

    window.addEventListener('scroll', () => {
      if (busy) return;
      clearTimeout(saveTimer);
      saveTimer = setTimeout(saveScroll, 200);
    }, { passive: true });

    document.addEventListener('click', e => {
      if (e.defaultPrevented) return;
      if (e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      const a = e.target.closest('a[href]');
      if (!a || a.target === '_blank' || a.hasAttribute('download')) return;
      if (shouldSkip(a.getAttribute('href'))) return;
      e.preventDefault();
      navigate(a.getAttribute('href'));
    });

    window.addEventListener('popstate', e => navigate(location.href, false, e.state && e.state.scrollY));
  }

  return { init, navigate };

})();

document.addEventListener('DOMContentLoaded', function () {

  Nav.init();
  Reveal.init();
  Counters.init();
  initSmoothScroll();
  SpaNav.init();

});

window.switchLang = function switchLang(lang) {
  var path = window.location.pathname;
  var base = path.replace(/^\/(kk|en)(\/|$)/, '/');
  if (base === '') base = '/';
  var newPath = (lang === 'ru') ? base : '/' + lang + base;
  window.location.href = newPath + window.location.search;
};
