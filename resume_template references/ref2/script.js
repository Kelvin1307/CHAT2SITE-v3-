/**
 * script.js — Timothy Kelvin M Portfolio
 * =========================================
 * Features:
 *  1. Custom glowing cursor with lerp lag & hover state
 *  2. Particle canvas background (hero section)
 *  3. Typewriter effect (hero tagline)
 *  4. Smooth navbar scroll + active link tracking
 *  5. Intersection Observer section reveal animations
 *  6. Pop / click animation on buttons
 *  7. Mobile navigation toggle
 *  8. Footer year & back-to-top
 *  9. Skill chips staggered animation
 * 10. prefers-reduced-motion guard
 */

'use strict';

// ─────────────────────────────────────────
// UTILITIES
// ─────────────────────────────────────────

/** Linear interpolation */
const lerp = (a, b, t) => a + (b - a) * t;

/** Check if the user prefers reduced motion */
const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

// ─────────────────────────────────────────
// 1. CUSTOM CURSOR WITH LERP LAG
// ─────────────────────────────────────────
(function initCursor() {
  // Don't run on touch devices or when reduced motion is preferred
  if (prefersReducedMotion) return;
  if (window.matchMedia('(max-width: 640px)').matches) return;

  const dot  = document.getElementById('cursorDot');
  const ring = document.getElementById('cursorRing');

  if (!dot || !ring) return;

  // Current mouse position (snaps immediately)
  let mouseX = window.innerWidth  / 2;
  let mouseY = window.innerHeight / 2;

  // Lerped ring position (lags behind)
  let ringX = mouseX;
  let ringY = mouseY;

  // Track mouse
  document.addEventListener('mousemove', (e) => {
    mouseX = e.clientX;
    mouseY = e.clientY;
  });

  // Hover detection — enlarge ring over interactive elements
  const hoverTargets = 'a, button, .project-card, .skill-chip, .contact-card, .pop-btn, [role="button"]';

  document.addEventListener('mouseover', (e) => {
    if (e.target.closest(hoverTargets)) {
      document.body.classList.add('cursor-hover');
    }
  });

  document.addEventListener('mouseout', (e) => {
    if (e.target.closest(hoverTargets)) {
      document.body.classList.remove('cursor-hover');
    }
  });

  // Hide cursor when leaving window
  document.addEventListener('mouseleave', () => {
    dot.style.opacity  = '0';
    ring.style.opacity = '0';
  });

  document.addEventListener('mouseenter', () => {
    dot.style.opacity  = '1';
    ring.style.opacity = '1';
  });

  // Animation loop — dot snaps, ring lerps
  function animateCursor() {
    // Dot follows mouse exactly
    dot.style.transform = `translate(calc(${mouseX}px - 50%), calc(${mouseY}px - 50%))`;

    // Ring lags with lerp factor
    ringX = lerp(ringX, mouseX, 0.12);
    ringY = lerp(ringY, mouseY, 0.12);
    ring.style.transform = `translate(calc(${ringX}px - 50%), calc(${ringY}px - 50%))`;

    requestAnimationFrame(animateCursor);
  }

  requestAnimationFrame(animateCursor);
})();

// ─────────────────────────────────────────
// 2. PARTICLE CANVAS (Hero background)
// ─────────────────────────────────────────
(function initParticles() {
  if (prefersReducedMotion) return;

  const hero = document.getElementById('hero');
  if (!hero) return;

  // Create canvas
  const canvas = document.createElement('canvas');
  canvas.style.cssText = `
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    pointer-events: none;
    z-index: 1;
    opacity: 0.45;
  `;
  hero.appendChild(canvas);

  const ctx = canvas.getContext('2d');

  let W, H, particles;

  // Particle class
  class Particle {
    constructor() {
      this.reset();
    }

    reset() {
      this.x    = Math.random() * W;
      this.y    = Math.random() * H;
      this.r    = Math.random() * 1.5 + 0.5;  // radius 0.5–2px
      this.vx   = (Math.random() - 0.5) * 0.3;
      this.vy   = (Math.random() - 0.5) * 0.3 - 0.1; // slight upward drift
      this.alpha = Math.random() * 0.5 + 0.2;
      // Colour varies between accent blue and accent cyan
      this.hue  = Math.random() > 0.5 ? 210 : 190; // 210 = blue, 190 = cyan-ish
    }

    update() {
      this.x += this.vx;
      this.y += this.vy;

      // Wrap around edges
      if (this.x < -5) this.x = W + 5;
      if (this.x > W + 5) this.x = -5;
      if (this.y < -5) this.y = H + 5;
      if (this.y > H + 5) this.y = -5;
    }

    draw() {
      ctx.beginPath();
      ctx.arc(this.x, this.y, this.r, 0, Math.PI * 2);
      ctx.fillStyle = `hsla(${this.hue}, 100%, 70%, ${this.alpha})`;
      ctx.fill();
    }
  }

  function resize() {
    W = canvas.width  = hero.offsetWidth;
    H = canvas.height = hero.offsetHeight;

    // Scale particle count with viewport area
    const count = Math.floor((W * H) / 14000);
    particles = Array.from({ length: Math.min(count, 90) }, () => new Particle());
  }

  function loop() {
    ctx.clearRect(0, 0, W, H);

    for (const p of particles) {
      p.update();
      p.draw();
    }

    // Draw faint connection lines between nearby particles
    for (let i = 0; i < particles.length; i++) {
      for (let j = i + 1; j < particles.length; j++) {
        const dx   = particles[i].x - particles[j].x;
        const dy   = particles[i].y - particles[j].y;
        const dist = Math.sqrt(dx * dx + dy * dy);
        const maxDist = 100;

        if (dist < maxDist) {
          ctx.beginPath();
          ctx.moveTo(particles[i].x, particles[i].y);
          ctx.lineTo(particles[j].x, particles[j].y);
          ctx.strokeStyle = `rgba(77, 166, 255, ${0.15 * (1 - dist / maxDist)})`;
          ctx.lineWidth = 0.5;
          ctx.stroke();
        }
      }
    }

    requestAnimationFrame(loop);
  }

  resize();
  window.addEventListener('resize', resize);
  requestAnimationFrame(loop);
})();

// ─────────────────────────────────────────
// 3. TYPEWRITER EFFECT
// ─────────────────────────────────────────
(function initTypewriter() {
  const el = document.getElementById('typewriter');
  if (!el) return;

  const phrases = [
    'Building end-to-end intelligent systems.',
    'Engineering features for the real world.',
    'Turning data into impact.',
    'From raw data to deployed insights.',
    'ML that ships. Systems that scale.',
  ];

  let phraseIdx  = 0;
  let charIdx    = 0;
  let deleting   = false;
  let pauseTicks = 0;

  const TYPING_SPEED  = prefersReducedMotion ? 0 : 50;  // ms per char
  const DELETING_SPEED = prefersReducedMotion ? 0 : 30;
  const PAUSE_AFTER   = 2200; // ms to hold full phrase
  const PAUSE_BEFORE  = 500;  // ms before typing next

  function tick() {
    const phrase = phrases[phraseIdx];

    if (!deleting) {
      // Type one character
      el.textContent = phrase.slice(0, charIdx + 1);
      charIdx++;

      if (charIdx === phrase.length) {
        // Phrase complete — pause then delete
        deleting = true;
        setTimeout(tick, PAUSE_AFTER);
        return;
      }
    } else {
      // Delete one character
      el.textContent = phrase.slice(0, charIdx - 1);
      charIdx--;

      if (charIdx === 0) {
        // All deleted — move to next phrase
        deleting = false;
        phraseIdx = (phraseIdx + 1) % phrases.length;
        setTimeout(tick, PAUSE_BEFORE);
        return;
      }
    }

    const speed = deleting ? DELETING_SPEED : TYPING_SPEED;
    setTimeout(tick, speed + (Math.random() * 20)); // slight jitter
  }

  // If reduced motion, just show first phrase
  if (prefersReducedMotion) {
    el.textContent = phrases[0];
  } else {
    setTimeout(tick, 900);
  }
})();

// ─────────────────────────────────────────
// 4. NAVBAR — scroll state + active links
// ─────────────────────────────────────────
(function initNavbar() {
  const navbar  = document.getElementById('navbar');
  const navLinks = document.querySelectorAll('.nav-link[data-section]');

  if (!navbar) return;

  // Add "scrolled" class when user scrolls past 80px
  function handleNavScroll() {
    if (window.scrollY > 80) {
      navbar.classList.add('scrolled');
    } else {
      navbar.classList.remove('scrolled');
    }

    // Highlight active nav link based on scroll position
    const sections = document.querySelectorAll('section[id]');
    let current = '';

    sections.forEach((section) => {
      const sectionTop = section.offsetTop - 120;
      if (window.scrollY >= sectionTop) {
        current = section.getAttribute('id');
      }
    });

    navLinks.forEach((link) => {
      link.classList.remove('active');
      if (link.getAttribute('data-section') === current) {
        link.classList.add('active');
      }
    });
  }

  window.addEventListener('scroll', handleNavScroll, { passive: true });
  handleNavScroll(); // run once on load
})();

// ─────────────────────────────────────────
// 5. MOBILE NAV TOGGLE
// ─────────────────────────────────────────
(function initMobileNav() {
  const toggle  = document.getElementById('navToggle');
  const navMenu = document.getElementById('navMenu');

  if (!toggle || !navMenu) return;

  toggle.addEventListener('click', () => {
    const isOpen = navMenu.classList.toggle('open');
    toggle.classList.toggle('open', isOpen);
    toggle.setAttribute('aria-expanded', String(isOpen));
  });

  // Close menu when a link is clicked
  navMenu.querySelectorAll('a').forEach((link) => {
    link.addEventListener('click', () => {
      navMenu.classList.remove('open');
      toggle.classList.remove('open');
      toggle.setAttribute('aria-expanded', 'false');
    });
  });

  // Close menu on outside click
  document.addEventListener('click', (e) => {
    if (!toggle.contains(e.target) && !navMenu.contains(e.target)) {
      navMenu.classList.remove('open');
      toggle.classList.remove('open');
      toggle.setAttribute('aria-expanded', 'false');
    }
  });
})();

// ─────────────────────────────────────────
// 6. INTERSECTION OBSERVER — section reveals
// ─────────────────────────────────────────
(function initReveal() {
  if (prefersReducedMotion) {
    // Immediately reveal everything
    document.querySelectorAll('.reveal-section').forEach((el) => {
      el.classList.add('revealed');
    });
    return;
  }

  const options = {
    root: null,
    rootMargin: '0px 0px -10% 0px',
    threshold: 0.08,
  };

  const observer = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (entry.isIntersecting) {
        entry.target.classList.add('revealed');
        observer.unobserve(entry.target); // fire once
      }
    });
  }, options);

  document.querySelectorAll('.reveal-section').forEach((el) => {
    observer.observe(el);
  });
})();

// ─────────────────────────────────────────
// 7. SKILLS — staggered chip animation
// ─────────────────────────────────────────
(function initSkillChips() {
  if (prefersReducedMotion) return;

  // After the skills section is revealed, stagger-animate each chip
  const skillsSection = document.getElementById('skills');
  if (!skillsSection) return;

  const chipObserver = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting) return;

      const chips = entry.target.querySelectorAll('.skill-chip');
      chips.forEach((chip, i) => {
        chip.style.opacity   = '0';
        chip.style.transform = 'translateY(12px)';
        chip.style.transition = `opacity 0.4s ease ${i * 0.06}s, transform 0.4s ease ${i * 0.06}s`;

        // Trigger reflow then animate
        requestAnimationFrame(() => {
          requestAnimationFrame(() => {
            chip.style.opacity   = '1';
            chip.style.transform = 'translateY(0)';
          });
        });
      });

      chipObserver.unobserve(entry.target);
    });
  }, { threshold: 0.1 });

  chipObserver.observe(skillsSection);
})();

// ─────────────────────────────────────────
// 8. POP / CLICK ANIMATION ON BUTTONS
// ─────────────────────────────────────────
(function initPopAnimation() {
  const popTargets = document.querySelectorAll('.pop-btn');

  popTargets.forEach((el) => {
    el.addEventListener('click', function () {
      // Remove class if already running (rapid clicks)
      this.classList.remove('pop-animate');

      // Force reflow
      void this.offsetWidth;

      // Add class to trigger CSS animation
      this.classList.add('pop-animate');

      // JS-driven scale sequence: 0.93 → 1.05 → 1
      if (!prefersReducedMotion) {
        this.style.transform = 'scale(0.93)';
        setTimeout(() => { this.style.transform = 'scale(1.05)'; }, 90);
        setTimeout(() => { this.style.transform = 'scale(1)';    }, 200);
      }
    });

    // Clean up the animation class so it can fire again
    el.addEventListener('animationend', function () {
      this.classList.remove('pop-animate');
    });
  });
})();

// ─────────────────────────────────────────
// 9. FOOTER YEAR
// ─────────────────────────────────────────
(function setFooterYear() {
  const el = document.getElementById('footerYear');
  if (el) el.textContent = new Date().getFullYear();
})();

// ─────────────────────────────────────────
// 10. SMOOTH SCROLL (augment anchor clicks)
// ─────────────────────────────────────────
(function initSmoothScroll() {
  document.querySelectorAll('a[href^="#"]').forEach((anchor) => {
    anchor.addEventListener('click', function (e) {
      const target = document.querySelector(this.getAttribute('href'));
      if (!target) return;

      e.preventDefault();

      const navHeight = 70;
      const top = target.getBoundingClientRect().top + window.scrollY - navHeight;

      window.scrollTo({
        top,
        behavior: prefersReducedMotion ? 'auto' : 'smooth',
      });
    });
  });
})();

// ─────────────────────────────────────────
// 11. PROJECT CARD — mouse-follow glow tilt
//     (subtle 3D perspective on hover)
// ─────────────────────────────────────────
(function initCardTilt() {
  if (prefersReducedMotion) return;
  if (window.matchMedia('(max-width: 640px)').matches) return;

  document.querySelectorAll('.project-card').forEach((card) => {
    card.addEventListener('mousemove', (e) => {
      const rect   = card.getBoundingClientRect();
      const cx     = rect.left + rect.width  / 2;
      const cy     = rect.top  + rect.height / 2;
      const dx     = (e.clientX - cx) / (rect.width  / 2);
      const dy     = (e.clientY - cy) / (rect.height / 2);

      // Subtle tilt: max ±6deg
      const rotateX = -dy * 6;
      const rotateY =  dx * 6;

      card.style.transform = `perspective(600px) rotateX(${rotateX}deg) rotateY(${rotateY}deg) translateY(-8px)`;
    });

    card.addEventListener('mouseleave', () => {
      card.style.transform = '';
      card.style.transition = 'transform 0.6s cubic-bezier(0.16, 1, 0.3, 1)';
    });

    card.addEventListener('mouseenter', () => {
      card.style.transition = 'transform 0.1s ease';
    });
  });
})();

// ─────────────────────────────────────────
// 12. CONTACT CARD — ripple click effect
// ─────────────────────────────────────────
(function initRipple() {
  if (prefersReducedMotion) return;

  document.querySelectorAll('.contact-card').forEach((card) => {
    card.addEventListener('click', function (e) {
      // Create ripple element
      const ripple = document.createElement('span');
      const rect   = this.getBoundingClientRect();
      const size   = Math.max(rect.width, rect.height);

      ripple.style.cssText = `
        position: absolute;
        width: ${size}px;
        height: ${size}px;
        left: ${e.clientX - rect.left - size / 2}px;
        top: ${e.clientY - rect.top  - size / 2}px;
        border-radius: 50%;
        background: radial-gradient(circle, rgba(77,166,255,0.25) 0%, transparent 70%);
        pointer-events: none;
        animation: rippleExpand 0.55s ease forwards;
        transform: scale(0);
        z-index: 0;
      `;

      // Inject keyframes if not already present
      if (!document.getElementById('rippleKeyframes')) {
        const style = document.createElement('style');
        style.id = 'rippleKeyframes';
        style.textContent = `
          @keyframes rippleExpand {
            to { transform: scale(2.5); opacity: 0; }
          }
        `;
        document.head.appendChild(style);
      }

      this.style.position = 'relative';
      this.style.overflow = 'hidden';
      this.appendChild(ripple);
      ripple.addEventListener('animationend', () => ripple.remove());
    });
  });
})();
