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

  /* ---------- hero ring: drag / swipe / arrows, with auto-rotate ---------- */
  const scene = document.querySelector('.scene');
  const ring = document.querySelector('.ring');
  const rig = document.querySelector('.rig');
  if (scene && ring) {
    const faces = ring.querySelectorAll('.face').length || 1;
    const step = 360 / faces;
    const AUTO = -13;            // degrees per second (negative = spins left)
    const DRAG = 0.38;           // degrees of spin per pixel dragged
    const IDLE_MS = 2200;        // auto-rotate resumes this long after you let go
    let angle = 0, velocity = 0, target = null;
    let dragging = false, captured = false, moved = 0, lastX = 0, lastT = 0, hover = false, idleAt = 0, last = performance.now();
    ring.classList.add('js');
    rig && (rig.style.transform = 'rotateX(6deg)');

    const paint = () => { ring.style.transform = `rotateY(${angle}deg)`; };
    const holdAuto = () => { idleAt = performance.now() + IDLE_MS; };

    function frame(now) {
      const dt = Math.min((now - last) / 1000, 0.05); last = now;
      if (!dragging) {
        if (target !== null) {                           // gliding to a chosen face
          angle += (target - angle) * Math.min(1, dt * 7);
          if (Math.abs(target - angle) < 0.15) { angle = target; target = null; holdAuto(); }
        } else if (Math.abs(velocity) > 2) {             // momentum after a flick
          angle += velocity * dt;
          velocity *= Math.pow(0.04, dt);                // smooth friction
          holdAuto();
        } else {
          velocity = 0;
          if (!reduce && !hover && now > idleAt) angle += AUTO * dt;   // gentle auto-rotate
        }
      }
      paint();
      requestAnimationFrame(frame);
    }

    scene.addEventListener('pointerdown', (e) => {
      if (e.pointerType === 'mouse' && e.button !== 0) return;
      dragging = true; moved = 0; velocity = 0; target = null;
      lastX = e.clientX; lastT = performance.now(); captured = false;
      scene.classList.add('dragging');
    });
    scene.addEventListener('pointermove', (e) => {
      if (!dragging) return;
      const now = performance.now(), dx = e.clientX - lastX, dtm = Math.max(now - lastT, 1);
      moved += Math.abs(dx);
      // Only grab the pointer once it is really a drag, so a plain tap still opens the product.
      if (!captured && moved > 6) { captured = true; try { scene.setPointerCapture(e.pointerId); } catch (_) {} }
      angle += dx * DRAG;
      velocity = 0.8 * velocity + 0.2 * ((dx * DRAG) / (dtm / 1000));  // smoothed flick speed
      lastX = e.clientX; lastT = now;
    });
    const release = () => {
      if (!dragging) return;
      dragging = false; scene.classList.remove('dragging');
      if (performance.now() - lastT > 90) velocity = 0;   // held still before letting go
      velocity = Math.max(-900, Math.min(900, velocity));
      holdAuto();
    };
    scene.addEventListener('pointerup', release);
    scene.addEventListener('pointercancel', release);
    scene.addEventListener('lostpointercapture', release);

    // A drag must not count as a click on a product.
    scene.addEventListener('click', (e) => { if (moved > 6) { e.preventDefault(); e.stopPropagation(); } }, true);

    // Trackpad / horizontal wheel
    scene.addEventListener('wheel', (e) => {
      if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
        e.preventDefault(); angle -= e.deltaX * 0.25; target = null; velocity = 0; holdAuto();
      }
    }, { passive: false });

    // Pause auto-rotate while the mouse is over it
    scene.addEventListener('mouseenter', () => { hover = true; });
    scene.addEventListener('mouseleave', () => { hover = false; holdAuto(); });

    // Arrow keys + on-screen arrows glide one product at a time
    const nudge = (dir) => { velocity = 0; target = (target === null ? Math.round(angle / step) * step : target) + dir * step; };
    scene.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowLeft') { nudge(-1); e.preventDefault(); }
      if (e.key === 'ArrowRight') { nudge(1); e.preventDefault(); }
    });
    document.querySelectorAll('[data-ring]').forEach((b) =>
      b.addEventListener('click', () => nudge(parseInt(b.dataset.ring, 10))));

    // Subtle depth tilt while hovering (not while dragging)
    if (rig && !reduce && fine) {
      scene.addEventListener('mousemove', (e) => {
        if (dragging) return;
        const r = scene.getBoundingClientRect();
        const y = (e.clientY - r.top) / r.height - 0.5;
        rig.style.transform = `rotateX(${-y * 12 + 6}deg)`;
      });
      scene.addEventListener('mouseleave', () => { rig.style.transform = 'rotateX(6deg)'; });
    }

    requestAnimationFrame(frame);
  }

  /* ---------- checkout: live delivery fee when the country changes ---------- */
  const country = document.querySelector('#checkout-form [name="country"]');
  const panel = document.querySelector('[data-quote-url]');
  if (country && panel) {
    const set = (id, text) => { const el = document.getElementById(id); if (el) el.textContent = text; };
    const update = () => {
      fetch(panel.dataset.quoteUrl + '?country=' + encodeURIComponent(country.value), { headers: { Accept: 'application/json' } })
        .then((r) => r.json())
        .then((q) => {
          set('ship-fee', q.fee_text); set('grand-total', q.total_text); set('pay-total', q.total_text); set('ship-eta', q.eta);
          const note = document.getElementById('charge-note');
          if (note) { note.textContent = q.charge_note; note.hidden = !q.charge_note; }
        })
        .catch(() => {});
    };
    country.addEventListener('change', update);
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
