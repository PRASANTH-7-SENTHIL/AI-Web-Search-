/* ==========================================================================
   AI Web Search & Retrieval — Landing Page 3D Scenes & Interactions
   Uses Three.js, GSAP ScrollTrigger, and IntersectionObserver with
   graceful fallbacks for mobile, offline, and prefers-reduced-motion.
   ========================================================================== */

(() => {
  'use strict';

  const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const isSmallScreen = window.innerWidth < 768;

  // ------------------------------------------------------------------------
  // 1. Sticky Transparent → Glass Navbar + Active Section Spy
  // ------------------------------------------------------------------------
  const navbar = document.getElementById('navbar');
  const navLinks = document.querySelectorAll('.nav-link');
  const sections = ['home', 'features', 'how-it-works', 'technology', 'about']
    .map((id) => document.getElementById(id))
    .filter(Boolean);

  function updateNavbar() {
    navbar.classList.toggle('scrolled', window.scrollY > 36);

    const scrollPos = window.scrollY + 140;
    let currentId = 'home';
    sections.forEach((sec) => {
      if (sec.offsetTop <= scrollPos) currentId = sec.id;
    });
    navLinks.forEach((link) => {
      link.classList.toggle('active', link.getAttribute('href') === `#${currentId}`);
    });
  }
  window.addEventListener('scroll', updateNavbar, { passive: true });
  updateNavbar();

  // Mobile drawer
  const navHamburger = document.getElementById('navHamburger');
  const mobileDrawer = document.getElementById('mobileDrawer');
  navHamburger.addEventListener('click', () => {
    const open = mobileDrawer.hidden;
    mobileDrawer.hidden = !open;
    navHamburger.setAttribute('aria-expanded', String(open));
  });
  mobileDrawer.querySelectorAll('a').forEach((a) => {
    a.addEventListener('click', () => {
      mobileDrawer.hidden = true;
      navHamburger.setAttribute('aria-expanded', 'false');
    });
  });

  // ------------------------------------------------------------------------
  // 2. Scroll Reveal (IntersectionObserver)
  // ------------------------------------------------------------------------
  const revealEls = document.querySelectorAll('.reveal');
  if (prefersReducedMotion || !('IntersectionObserver' in window)) {
    revealEls.forEach((el) => el.classList.add('visible'));
  } else {
    const revealObs = new IntersectionObserver(
      (entries, observer) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add('visible');
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.14, rootMargin: '0px 0px -40px 0px' }
    );
    revealEls.forEach((el) => revealObs.observe(el));
  }

  // Workflow steps remain visible by default (never hidden by ScrollTrigger opacity)
  if (!prefersReducedMotion && window.gsap && window.ScrollTrigger) {
    gsap.registerPlugin(ScrollTrigger);
  }

  // ------------------------------------------------------------------------
  // 3. Interactive 3D Hover Tilt on Feature Cards
  // ------------------------------------------------------------------------
  if (!prefersReducedMotion && !isSmallScreen) {
    document.querySelectorAll('.tilt-card').forEach((card) => {
      card.addEventListener('mousemove', (e) => {
        const rect = card.getBoundingClientRect();
        const x = (e.clientX - rect.left) / rect.width - 0.5;
        const y = (e.clientY - rect.top) / rect.height - 0.5;
        card.style.transform = `perspective(900px) rotateX(${(-y * 9).toFixed(2)}deg) rotateY(${(x * 9).toFixed(2)}deg) translateY(-6px)`;
      });
      card.addEventListener('mouseleave', () => {
        card.style.transform = '';
      });
    });
  }

  // ------------------------------------------------------------------------
  // 4. URL Research Showcase Tabs
  // ------------------------------------------------------------------------
  const urlTabs = document.querySelectorAll('[data-url-tab]');
  urlTabs.forEach((tab) => {
    tab.addEventListener('click', () => {
      const target = tab.dataset.urlTab;
      urlTabs.forEach((t) => t.classList.toggle('active', t === tab));
      document.querySelectorAll('.browser-pane').forEach((pane) => {
        pane.classList.toggle('active', pane.id === `urlPane-${target}`);
      });
    });
  });

  // ------------------------------------------------------------------------
  // 5. Three.js Hero 3D Scene (Particles + Connected Neural Core)
  // ------------------------------------------------------------------------
  function initHeroThree() {
    if (prefersReducedMotion || isSmallScreen || !window.THREE) return;
    const canvas = document.getElementById('heroCanvas');
    if (!canvas) return;

    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: 'low-power' });
    } catch {
      return; // Fallback to CSS 3D visual
    }

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(50, canvas.clientWidth / Math.max(canvas.clientHeight, 1), 0.1, 100);
    camera.position.z = 11;

    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.8));
    renderer.setSize(canvas.clientWidth, canvas.clientHeight, false);

    // Subtle floating blue particle field
    const count = 240;
    const positions = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      positions[i * 3] = (Math.random() - 0.5) * 26;
      positions[i * 3 + 1] = (Math.random() - 0.5) * 14;
      positions[i * 3 + 2] = (Math.random() - 0.5) * 12;
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    const mat = new THREE.PointsMaterial({
      color: 0x6EC0FF,
      size: 0.08,
      transparent: true,
      opacity: 0.68
    });
    const particles = new THREE.Points(geo, mat);
    scene.add(particles);

    // Orbiting wireframe globe on right side
    const sphereGeo = new THREE.SphereGeometry(2.6, 22, 16);
    const sphereMat = new THREE.MeshBasicMaterial({
      color: 0x1579E6,
      wireframe: true,
      transparent: true,
      opacity: 0.18
    });
    const globe = new THREE.Mesh(sphereGeo, sphereMat);
    globe.position.set(4.1, 0.2, -1);
    scene.add(globe);

    const ringGeo = new THREE.TorusGeometry(3.8, 0.025, 10, 80);
    const ringMat = new THREE.MeshBasicMaterial({ color: 0x6EC0FF, transparent: true, opacity: 0.34 });
    const ring = new THREE.Mesh(ringGeo, ringMat);
    ring.position.copy(globe.position);
    ring.rotation.x = Math.PI * 0.42;
    ring.rotation.y = -0.25;
    scene.add(ring);

    // Mouse parallax
    let mx = 0, my = 0;
    window.addEventListener('mousemove', (e) => {
      mx = (e.clientX / window.innerWidth - 0.5) * 0.8;
      my = (e.clientY / window.innerHeight - 0.5) * 0.5;
    }, { passive: true });

    window.addEventListener('resize', () => {
      const w = canvas.clientWidth;
      const h = Math.max(canvas.clientHeight, 1);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h, false);
    });

    function animate() {
      requestAnimationFrame(animate);
      particles.rotation.y += 0.0008;
      particles.rotation.x += 0.0003;
      globe.rotation.y += 0.0035;
      ring.rotation.z += 0.004;
      camera.position.x += (mx - camera.position.x) * 0.03;
      camera.position.y += (-my - camera.position.y) * 0.03;
      camera.lookAt(0, 0, 0);
      renderer.render(scene, camera);
    }
    animate();
  }

  // ------------------------------------------------------------------------
  // 6. Lazy-Loaded Three.js 3D AI Research Core Showcase
  // ------------------------------------------------------------------------
  function initCoreThree() {
    if (prefersReducedMotion || !window.THREE) return;
    const canvas = document.getElementById('coreCanvas');
    if (!canvas) return;

    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: 'low-power' });
    } catch {
      return;
    }

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(45, canvas.clientWidth / Math.max(canvas.clientHeight, 1), 0.1, 100);
    camera.position.z = 8.5;

    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.8));
    renderer.setSize(canvas.clientWidth, canvas.clientHeight, false);

    // Central glowing icosahedron core
    const coreGeo = new THREE.IcosahedronGeometry(1.75, 1);
    const coreMat = new THREE.MeshBasicMaterial({
      color: 0x3B9BFF,
      wireframe: true,
      transparent: true,
      opacity: 0.55
    });
    const core = new THREE.Mesh(coreGeo, coreMat);
    scene.add(core);

    // Outer rotating rings
    const r1 = new THREE.Mesh(
      new THREE.TorusGeometry(2.8, 0.03, 12, 72),
      new THREE.MeshBasicMaterial({ color: 0x72C5FF, transparent: true, opacity: 0.45 })
    );
    r1.rotation.x = 1.1;
    scene.add(r1);

    const r2 = new THREE.Mesh(
      new THREE.TorusGeometry(3.45, 0.02, 12, 72),
      new THREE.MeshBasicMaterial({ color: 0x1579E6, transparent: true, opacity: 0.35 })
    );
    r2.rotation.x = -0.8;
    r2.rotation.y = 0.5;
    scene.add(r2);

    // Orbiting data node particles
    const nodes = [];
    const nodeGeo = new THREE.SphereGeometry(0.11, 12, 12);
    const nodeMat = new THREE.MeshBasicMaterial({ color: 0xEAF3FF });
    for (let i = 0; i < 12; i++) {
      const n = new THREE.Mesh(nodeGeo, nodeMat);
      n.userData = { angle: (i / 12) * Math.PI * 2, radius: 2.6 + (i % 3) * 0.45, speed: 0.008 + (i % 4) * 0.003 };
      nodes.push(n);
      scene.add(n);
    }

    function animate() {
      requestAnimationFrame(animate);
      core.rotation.y += 0.006;
      core.rotation.x += 0.003;
      r1.rotation.z += 0.007;
      r2.rotation.z -= 0.005;
      nodes.forEach((n) => {
        n.userData.angle += n.userData.speed;
        n.position.set(
          Math.cos(n.userData.angle) * n.userData.radius,
          Math.sin(n.userData.angle * 1.4) * 1.1,
          Math.sin(n.userData.angle) * n.userData.radius
        );
      });
      renderer.render(scene, camera);
    }
    animate();
  }

  // Lazy initialize 3D scenes
  initHeroThree();
  const coreStage = document.getElementById('coreStage');
  if (coreStage && 'IntersectionObserver' in window) {
    const coreObs = new IntersectionObserver((entries, obs) => {
      if (entries[0].isIntersecting) {
        initCoreThree();
        obs.disconnect();
      }
    }, { threshold: 0.1 });
    coreObs.observe(coreStage);
  }

  // ------------------------------------------------------------------------
  // 7. Subtle 2D Particle Background on Final CTA
  // ------------------------------------------------------------------------
  const ctaCanvas = document.getElementById('ctaCanvas');
  if (ctaCanvas && !prefersReducedMotion) {
    const ctx = ctaCanvas.getContext('2d');
    const resize = () => {
      ctaCanvas.width = ctaCanvas.clientWidth;
      ctaCanvas.height = ctaCanvas.clientHeight;
    };
    resize();
    window.addEventListener('resize', resize);

    const dots = Array.from({ length: 34 }, () => ({
      x: Math.random() * ctaCanvas.width,
      y: Math.random() * ctaCanvas.height,
      r: 1 + Math.random() * 2,
      vx: (Math.random() - 0.5) * 0.35,
      vy: (Math.random() - 0.5) * 0.35
    }));

    function drawCTA() {
      ctx.clearRect(0, 0, ctaCanvas.width, ctaCanvas.height);
      ctx.fillStyle = 'rgba(110, 192, 255, 0.45)';
      dots.forEach((d) => {
        d.x += d.vx;
        d.y += d.vy;
        if (d.x < 0 || d.x > ctaCanvas.width) d.vx *= -1;
        if (d.y < 0 || d.y > ctaCanvas.height) d.vy *= -1;
        ctx.beginPath();
        ctx.arc(d.x, d.y, d.r, 0, Math.PI * 2);
        ctx.fill();
      });
      requestAnimationFrame(drawCTA);
    }
    drawCTA();
  }

  // ------------------------------------------------------------------------
  // 8. Login / Sign Up Modal (Preserves Navigation to Workspace app.html)
  // ------------------------------------------------------------------------
  const authModal = document.getElementById('authModal');
  const authTabs = document.querySelectorAll('.auth-tab');
  const authNameField = document.getElementById('authNameField');
  const authTitle = document.getElementById('authModalTitle');
  const authSubtitle = document.getElementById('authModalSubtitle');
  const authSubmitBtn = document.getElementById('authSubmitBtn');

  function openAuth(mode) {
    window.location.href = mode === 'signup' ? 'login.html?mode=signup' : 'login.html';
  }

  function setAuthMode(mode) {
    const isSignup = mode === 'signup';
    authTabs.forEach((t) => t.classList.toggle('active', t.dataset.authTab === mode));
    authNameField.hidden = !isSignup;
    authTitle.textContent = isSignup ? 'Create your free account' : 'Welcome back';
    authSubtitle.textContent = isSignup
      ? 'Start researching smarter with AI Web Search & Retrieval.'
      : 'Sign in to continue to your AI Web Search workspace.';
    authSubmitBtn.textContent = isSignup ? 'Create Account & Launch' : 'Login to Workspace';
  }

  document.getElementById('openLoginBtn').addEventListener('click', () => openAuth('login'));
  document.getElementById('openSignupBtn').addEventListener('click', () => openAuth('signup'));
  document.getElementById('ctaSignupBtn').addEventListener('click', () => openAuth('signup'));
  document.querySelectorAll('[data-open-auth]').forEach((btn) => {
    btn.addEventListener('click', () => {
      mobileDrawer.hidden = true;
      openAuth(btn.dataset.openAuth);
    });
  });

  authTabs.forEach((tab) => {
    tab.addEventListener('click', () => setAuthMode(tab.dataset.authTab));
  });

  document.getElementById('closeAuthModal').addEventListener('click', () => {
    authModal.hidden = true;
  });
  authModal.addEventListener('click', (e) => {
    if (e.target === authModal) authModal.hidden = true;
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') authModal.hidden = true;
  });

  document.getElementById('authForm').addEventListener('submit', (e) => {
    e.preventDefault();
    window.location.href = 'app.html';
  });
})();
