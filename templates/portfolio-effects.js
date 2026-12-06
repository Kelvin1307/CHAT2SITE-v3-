(() => {
  "use strict";

  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const finePointer = window.matchMedia("(hover: hover) and (pointer: fine)").matches;
  const body = document.body;
  const footerYear = document.getElementById("footerYear");
  if (footerYear) footerYear.textContent = String(new Date().getFullYear());

  const pointerGlow = document.createElement("div");
  pointerGlow.className = "motion-pointer-glow";
  pointerGlow.setAttribute("aria-hidden", "true");
  body.append(pointerGlow);

  if (finePointer && !reducedMotion) {
    const dot = document.createElement("div");
    const ring = document.createElement("div");
    dot.className = "motion-cursor-dot";
    ring.className = "motion-cursor-ring";
    dot.setAttribute("aria-hidden", "true");
    ring.setAttribute("aria-hidden", "true");
    body.append(dot, ring);
    body.classList.add("motion-pointer-active");

    let pointerX = window.innerWidth / 2;
    let pointerY = window.innerHeight / 2;
    let ringX = pointerX;
    let ringY = pointerY;

    window.addEventListener("pointermove", (event) => {
      pointerX = event.clientX;
      pointerY = event.clientY;
      body.style.setProperty("--pointer-x", `${pointerX}px`);
      body.style.setProperty("--pointer-y", `${pointerY}px`);
    }, { passive: true });

    document.addEventListener("pointerover", (event) => {
      if (event.target instanceof Element && event.target.closest("a, button, [role='button'], .motion-card")) {
        body.classList.add("motion-cursor-hover");
      }
    });

    document.addEventListener("pointerout", (event) => {
      if (event.target instanceof Element && event.target.closest("a, button, [role='button'], .motion-card")) {
        body.classList.remove("motion-cursor-hover");
      }
    });

    document.addEventListener("pointerleave", () => {
      body.classList.remove("motion-pointer-active");
    });
    document.addEventListener("pointerenter", () => {
      body.classList.add("motion-pointer-active");
    });

    const animateCursor = () => {
      ringX += (pointerX - ringX) * 0.14;
      ringY += (pointerY - ringY) * 0.14;
      dot.style.transform = `translate3d(${pointerX}px, ${pointerY}px, 0)`;
      ring.style.transform = `translate3d(${ringX}px, ${ringY}px, 0)`;
      requestAnimationFrame(animateCursor);
    };
    requestAnimationFrame(animateCursor);
  }

  const cardSelector = [
    ".project-card", ".project", ".case-card", ".work-row", ".project-row",
    ".project-list article", ".gallery-item", ".record", ".edu-card",
    ".timeline-content", ".contact-card", ".cert-item", ".recognition", ".list-items li",
  ].join(", ");
  const cards = [...document.querySelectorAll(cardSelector)];
  cards.forEach((card, index) => {
    card.classList.add("motion-card", "motion-reveal");
    card.style.setProperty("--reveal-delay", `${Math.min(index % 6, 5) * 65}ms`);

    if (finePointer && !reducedMotion) {
      card.classList.add("motion-tilting");
      card.addEventListener("pointermove", (event) => {
        if (event.pointerType !== "mouse") return;
        const bounds = card.getBoundingClientRect();
        const x = (event.clientX - bounds.left) / bounds.width;
        const y = (event.clientY - bounds.top) / bounds.height;
        card.style.setProperty("--card-x", `${x * 100}%`);
        card.style.setProperty("--card-y", `${y * 100}%`);
        card.style.setProperty("--tilt-x", `${(x - 0.5) * 5}deg`);
        card.style.setProperty("--tilt-y", `${(0.5 - y) * 5}deg`);
      });
      card.addEventListener("pointerleave", () => {
        card.style.removeProperty("--tilt-x");
        card.style.removeProperty("--tilt-y");
      });
    }
  });

  const projectCards = document.querySelectorAll([
    ".project-card", ".project", ".case-card", ".work-row", ".project-row",
    ".project-list article", ".gallery-item", ".record",
  ].join(", "));
  projectCards.forEach((card) => {
    const existingAction = card.querySelector(".project-launch, .file-link");
    if (existingAction) {
      existingAction.classList.add("project-launch");
      return;
    }

    const sourceLink = [...card.querySelectorAll("a[href]")].find((link) => {
      const href = link.getAttribute("href").trim();
      if (!href || href.startsWith("#") || /^(mailto|tel):/i.test(href)) return false;
      try {
        return ["http:", "https:"].includes(new URL(href, document.baseURI).protocol);
      } catch {
        return false;
      }
    });
    if (!sourceLink) return;

    let actionHost = card.querySelector(".case-copy, .gallery-caption, .file-body");
    if (!actionHost) {
      const index = card.querySelector(".project-number, .work-index, .record-date");
      if (index && index.parentElement === card) actionHost = index.nextElementSibling;
    }
    (actionHost || card).append(Object.assign(document.createElement("a"), {
      className: "project-launch",
      href: sourceLink.href,
      target: "_blank",
      rel: "noopener noreferrer",
      textContent: "Launch App ↗",
    }));
    const action = (actionHost || card).lastElementChild;
    const title = card.querySelector("h3, .project-title");
    if (title) action.setAttribute("aria-label", `Launch ${title.textContent.trim()} in a new tab`);
  });

  const skillContainers = document.querySelectorAll(
    ".skills-grid, .skill-list, .skill-cloud, .skills, .stack, .skill-grid, .skill-strip"
  );
  skillContainers.forEach((container) => {
    const skills = [...container.children].filter((item) =>
      item.matches("span, li, .skill-card, .skill-tag, .skill-badge")
    );
    if (skills.length > 10) container.classList.add("motion-skills-many");
  });

  const heroes = document.querySelectorAll("#hero, .hero, .cover");
  heroes.forEach((hero) => {
    hero.classList.add("motion-hero", "motion-reveal");
    hero.addEventListener("pointerdown", (event) => {
      if (reducedMotion || event.button !== 0 || !event.isPrimary) return;
      const bounds = hero.getBoundingClientRect();
      const size = Math.max(bounds.width, bounds.height) * 0.8;
      const ripple = document.createElement("span");
      ripple.className = "motion-ripple";
      ripple.setAttribute("aria-hidden", "true");
      ripple.style.setProperty("--ripple-size", `${size}px`);
      ripple.style.setProperty("--ripple-x", `${event.clientX - bounds.left}px`);
      ripple.style.setProperty("--ripple-y", `${event.clientY - bounds.top}px`);
      hero.append(ripple);
      ripple.addEventListener("animationend", () => ripple.remove(), { once: true });
    });
  });

  document.addEventListener("click", (event) => {
    if (!(event.target instanceof Element)) return;
    const card = event.target.closest(".motion-card");
    if (!card || reducedMotion) return;
    card.classList.remove("motion-popping");
    void card.offsetWidth;
    card.classList.add("motion-popping");
    card.addEventListener("animationend", () => card.classList.remove("motion-popping"), { once: true });
  });

  const sections = [...document.querySelectorAll("main section, main > section, .cover")];
  sections.forEach((section) => section.classList.add("motion-reveal"));
  const revealItems = [...new Set([...sections, ...cards, ...heroes])];

  if (!reducedMotion && "IntersectionObserver" in window) {
    body.classList.add("motion-ready");
    const observer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        entry.target.classList.add("motion-visible");
        observer.unobserve(entry.target);
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
    revealItems.forEach((item) => observer.observe(item));
  } else {
    revealItems.forEach((item) => item.classList.add("motion-visible"));
  }

  const header = document.querySelector("header");
  const nav = header && header.querySelector("nav");
  if (header) header.classList.add("motion-nav-host");

  if (!document.getElementById("navToggle")) {
    if (header && nav) {
      const toggle = document.createElement("button");
      toggle.className = "motion-nav-toggle";
      toggle.type = "button";
      toggle.setAttribute("aria-label", "Toggle navigation");
      toggle.setAttribute("aria-expanded", "false");
      toggle.setAttribute("aria-controls", "motionPortfolioNav");
      toggle.innerHTML = "<span></span>";
      nav.id = "motionPortfolioNav";
      nav.classList.add("motion-mobile-nav");
      header.insertBefore(toggle, nav);

      const closeMenu = () => {
        nav.classList.remove("motion-menu-open");
        toggle.setAttribute("aria-expanded", "false");
      };
      toggle.addEventListener("click", () => {
        const isOpen = nav.classList.toggle("motion-menu-open");
        toggle.setAttribute("aria-expanded", String(isOpen));
      });
      nav.addEventListener("click", (event) => {
        if (event.target instanceof Element && event.target.closest("a")) closeMenu();
      });
      document.addEventListener("keydown", (event) => {
        if (event.key === "Escape") closeMenu();
      });
    }
  }
})();
