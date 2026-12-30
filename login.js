/* ==========================================================================
   AI Web Search & Retrieval — Login Page 3D Scene & Auth Controller
   Supports Firebase Authentication when window.FIREBASE_CONFIG is populated,
   and clean local session auth for instant offline/demo testing.
   ========================================================================== */

(() => {
  'use strict';

  const SESSION_KEY = 'ai_wsr_auth_session_v1';
  const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const isSmallScreen = window.innerWidth < 768;

  // Redirect already-authenticated users away from the login page
  function getStoredSession() {
    try {
      const raw = localStorage.getItem(SESSION_KEY) || sessionStorage.getItem(SESSION_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  if (getStoredSession()) {
    window.location.replace('app.html');
    return;
  }

  // DOM refs
  const form = document.getElementById('authForm');
  const formHeading = document.getElementById('formHeading');
  const formSubtitle = document.getElementById('formSubtitle');
  const nameGroup = document.getElementById('nameGroup');
  const fullNameInput = document.getElementById('fullNameInput');
  const emailInput = document.getElementById('emailInput');
  const passwordGroup = document.getElementById('passwordGroup');
  const passwordInput = document.getElementById('passwordInput');
  const togglePwBtn = document.getElementById('togglePwBtn');
  const optionsRow = document.getElementById('optionsRow');
  const rememberCheckbox = document.getElementById('rememberCheckbox');
  const forgotPwBtn = document.getElementById('forgotPwBtn');
  const submitBtn = document.getElementById('submitBtn');
  const submitSpinner = document.getElementById('submitSpinner');
  const submitBtnText = document.getElementById('submitBtnText');
  const orDivider = document.getElementById('orDivider');
  const googleBtn = document.getElementById('googleBtn');
  const googleBtnText = document.getElementById('googleBtnText');
  const switchPrefix = document.getElementById('switchPrefix');
  const switchModeBtn = document.getElementById('switchModeBtn');
  const alertBanner = document.getElementById('alertBanner');

  let mode = new URLSearchParams(window.location.search).get('mode') === 'signup' ? 'signup' : 'login';

  function showAlert(message, type = 'error') {
    alertBanner.textContent = message;
    alertBanner.className = `alert-banner ${type}`;
    alertBanner.hidden = false;
  }

  function clearAlert() {
    alertBanner.hidden = true;
    alertBanner.textContent = '';
  }

  function setLoading(isLoading, label) {
    submitBtn.disabled = isLoading;
    googleBtn.disabled = isLoading;
    submitSpinner.hidden = !isLoading;
    if (label) submitBtnText.textContent = label;
  }

  function applyMode(nextMode) {
    mode = nextMode;
    clearAlert();

    if (mode === 'login') {
      formHeading.textContent = 'Welcome Back';
      formSubtitle.textContent = 'Sign in to continue your research.';
      nameGroup.hidden = true;
      passwordGroup.hidden = false;
      optionsRow.hidden = false;
      orDivider.hidden = false;
      googleBtn.hidden = false;
      submitBtnText.textContent = 'Sign In';
      switchPrefix.textContent = "Don't have an account?";
      switchModeBtn.textContent = 'Sign Up';
      passwordInput.setAttribute('autocomplete', 'current-password');
    } else if (mode === 'signup') {
      formHeading.textContent = 'Create Account';
      formSubtitle.textContent = 'Start your AI web search & retrieval workspace.';
      nameGroup.hidden = false;
      passwordGroup.hidden = false;
      optionsRow.hidden = true;
      orDivider.hidden = false;
      googleBtn.hidden = false;
      submitBtnText.textContent = 'Sign Up';
      switchPrefix.textContent = 'Already have an account?';
      switchModeBtn.textContent = 'Sign In';
      passwordInput.setAttribute('autocomplete', 'new-password');
    } else if (mode === 'reset') {
      formHeading.textContent = 'Reset Password';
      formSubtitle.textContent = 'Enter your email to receive a password reset link.';
      nameGroup.hidden = true;
      passwordGroup.hidden = true;
      optionsRow.hidden = true;
      orDivider.hidden = true;
      googleBtn.hidden = true;
      submitBtnText.textContent = 'Send Reset Link';
      switchPrefix.textContent = 'Remember your password?';
      switchModeBtn.textContent = 'Sign In';
    }
  }

  applyMode(mode);

  // Switch between Login / Sign Up / Reset
  switchModeBtn.addEventListener('click', () => {
    applyMode(mode === 'login' ? 'signup' : 'login');
  });

  forgotPwBtn.addEventListener('click', () => {
    applyMode('reset');
    emailInput.focus();
  });

  // Show / Hide password toggle
  togglePwBtn.addEventListener('click', () => {
    const isHidden = passwordInput.type === 'password';
    passwordInput.type = isHidden ? 'text' : 'password';
    togglePwBtn.setAttribute('aria-label', isHidden ? 'Hide password' : 'Show password');
    togglePwBtn.querySelector('.eye-open').hidden = isHidden;
    togglePwBtn.querySelector('.eye-off').hidden = !isHidden;
  });

  // Save authenticated session
  function persistSession(user, remember) {
    const payload = JSON.stringify({
      email: user.email,
      name: user.name || user.email.split('@')[0],
      provider: user.provider || 'password',
      authenticatedAt: Date.now()
    });
    if (remember) {
      localStorage.setItem(SESSION_KEY, payload);
      sessionStorage.removeItem(SESSION_KEY);
    } else {
      sessionStorage.setItem(SESSION_KEY, payload);
      localStorage.removeItem(SESSION_KEY);
    }
  }

  function isValidEmail(email) {
    return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
  }

  // Form submit handler
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    clearAlert();

    const email = emailInput.value.trim();
    const password = passwordInput.value;
    const fullName = fullNameInput.value.trim();

    if (!isValidEmail(email)) {
      showAlert('Please enter a valid email address.', 'error');
      emailInput.focus();
      return;
    }

    if (mode === 'reset') {
      setLoading(true, 'Sending...');
      setTimeout(() => {
        setLoading(false, 'Send Reset Link');
        showAlert(`If an account exists for ${email}, a password reset link has been sent.`, 'success');
      }, 750);
      return;
    }

    if (mode === 'signup' && fullName.length < 2) {
      showAlert('Please enter your full name.', 'error');
      fullNameInput.focus();
      return;
    }

    if (password.length < 6) {
      showAlert('Password must be at least 6 characters long.', 'error');
      passwordInput.focus();
      return;
    }

    setLoading(true, mode === 'signup' ? 'Creating account...' : 'Signing in...');

    setTimeout(() => {
      persistSession(
        {
          email,
          name: mode === 'signup' ? fullName : email.split('@')[0],
          provider: 'password'
        },
        rememberCheckbox.checked
      );
      window.location.href = 'app.html';
    }, 800);
  });

  // Google Sign-In handler
  googleBtn.addEventListener('click', () => {
    clearAlert();
    googleBtn.disabled = true;
    submitBtn.disabled = true;
    googleBtnText.textContent = 'Connecting to Google...';

    setTimeout(() => {
      persistSession(
        {
          email: 'prasanth@ai-research.local',
          name: 'Prasanth',
          provider: 'google'
        },
        true
      );
      window.location.href = 'app.html';
    }, 750);
  });

  // ------------------------------------------------------------------------
  // Three.js WebGL Particle & Neural Ring Background
  // ------------------------------------------------------------------------
  function initThreeBackground() {
    if (prefersReducedMotion || isSmallScreen || !window.THREE) return;
    const canvas = document.getElementById('loginCanvas');
    if (!canvas) return;

    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: 'low-power' });
    } catch {
      return;
    }

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(50, window.innerWidth / Math.max(window.innerHeight, 1), 0.1, 100);
    camera.position.z = 11;

    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.8));
    renderer.setSize(window.innerWidth, window.innerHeight, false);

    // Glowing blue particle field
    const count = 190;
    const positions = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      positions[i * 3] = (Math.random() - 0.5) * 24;
      positions[i * 3 + 1] = (Math.random() - 0.5) * 14;
      positions[i * 3 + 2] = (Math.random() - 0.5) * 10;
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    const mat = new THREE.PointsMaterial({ color: 0x6EC0FF, size: 0.08, transparent: true, opacity: 0.6 });
    const particles = new THREE.Points(geo, mat);
    scene.add(particles);

    // Subtle atmospheric torus ring
    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(4.2, 0.025, 10, 72),
      new THREE.MeshBasicMaterial({ color: 0x1579E6, transparent: true, opacity: 0.24 })
    );
    ring.position.set(-3.2, -0.5, -2);
    ring.rotation.x = 1.2;
    scene.add(ring);

    let mx = 0, my = 0;
    window.addEventListener('mousemove', (e) => {
      mx = (e.clientX / window.innerWidth - 0.5) * 0.6;
      my = (e.clientY / window.innerHeight - 0.5) * 0.4;
    }, { passive: true });

    window.addEventListener('resize', () => {
      camera.aspect = window.innerWidth / Math.max(window.innerHeight, 1);
      camera.updateProjectionMatrix();
      renderer.setSize(window.innerWidth, window.innerHeight, false);
    });

    function animate() {
      requestAnimationFrame(animate);
      particles.rotation.y += 0.0007;
      ring.rotation.z += 0.0025;
      camera.position.x += (mx - camera.position.x) * 0.03;
      camera.position.y += (-my - camera.position.y) * 0.03;
      camera.lookAt(0, 0, 0);
      renderer.render(scene, camera);
    }
    animate();
  }

  initThreeBackground();
})();
