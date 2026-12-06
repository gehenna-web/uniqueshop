(function () {
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const fine = window.matchMedia('(pointer: fine)').matches;

  /* sticky header shadow */
  const header = document.querySelector('header.site');
  const onScroll = () => header && header.classList.toggle('scrolled', window.scrollY > 10);
  window.addEventListener('scroll', onScroll, { passive: true }); onScroll();

  /* mobile menu */
  const toggle = document.querySelector('.menu-toggle');
  if (toggle) toggle.addEventListener('click', () => document.querySelector('.links').classList.toggle('open'));

  /* scroll reveal */
  const io = 'IntersectionObserver' in window ? new IntersectionObserver((entries) => {
    entries.forEach((e) => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } });
  }, { threshold: 0.12 }) : null;
  document.querySelectorAll('.reveal').forEach((el, i) => {
    el.style.setProperty('--d', el.dataset.d || (i % 4));
    io ? io.observe(el) : el.classList.add('in');
  });

  /* 3D tilt on product cards, category tiles and the detail image */
  function tilt(el, max) {
    if (reduce || !fine) return;
    el.addEventListener('mousemove', (e) => {
      const r = el.getBoundingClientRect();
      const px = (e.clientX - r.left) / r.width, py = (e.clientY - r.top) / r.height;
      el.style.transform = `rotateX(${(0.5 - py) * max}deg) rotateY(${(px - 0.5) * max}deg) translateZ(14px)`;
      el.style.setProperty('--gx', px * 100 + '%'); el.style.setProperty('--gy', py * 100 + '%');
    });
    el.addEventListener('mouseleave', () => { el.style.transform = ''; });
  }
  document.querySelectorAll('.card').forEach((el) => tilt(el, 14));
  document.querySelectorAll('.cat').forEach((el) => tilt(el, 10));
  document.querySelectorAll('.stage .big').forEach((el) => tilt(el, 9));

  /* hero scene follows the mouse (parallax depth) */
  const scene = document.querySelector('.scene');
  const rig = document.querySelector('.rig');
  if (scene && rig && !reduce && fine) {
    scene.addEventListener('mousemove', (e) => {
      const r = scene.getBoundingClientRect();
      const x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
      rig.style.transform = `rotateX(${-y * 14 + 6}deg) rotateY(${x * 18}deg)`;
    });
    scene.addEventListener('mouseleave', () => { rig.style.transform = 'rotateX(6deg)'; });
    rig.style.transform = 'rotateX(6deg)';
  }

  /* quantity steppers */
  document.querySelectorAll('.qty').forEach((q) => {
    const input = q.querySelector('input');
    q.querySelectorAll('button').forEach((b) => b.addEventListener('click', () => {
      const max = parseInt(input.max || '99', 10);
      let v = parseInt(input.value || '1', 10) + (b.dataset.step === '+' ? 1 : -1);
      input.value = Math.min(Math.max(v, 1), max);
    }));
  });

  /* cart badge pop after adding */
  const badge = document.querySelector('.badge');
  if (badge && sessionStorage.getItem('added')) {
    badge.classList.add('pop'); sessionStorage.removeItem('added');
  }
  document.querySelectorAll('form[action*="/bag/add/"]').forEach((f) =>
    f.addEventListener('submit', () => sessionStorage.setItem('added', '1')));

  /* confetti on the confirmed-order page */
  if (document.body.dataset.confetti && !reduce) {
    const colors = ['#2a9bff', '#5cb8ff', '#a9dcff', '#ffffff', '#ffd27a'];
    for (let i = 0; i < 70; i++) {
      const c = document.createElement('i'); c.className = 'confetti';
      c.style.left = Math.random() * 100 + 'vw';
      c.style.background = colors[i % colors.length];
      c.style.border = '1px solid #cfe9ff';
      c.style.setProperty('--x', (Math.random() * 200 - 100) + 'px');
      c.style.animationDuration = 2.4 + Math.random() * 2.6 + 's';
      c.style.animationDelay = Math.random() * 1.2 + 's';
      document.body.appendChild(c);
      setTimeout(() => c.remove(), 7000);
    }
  }
})();
