/**
 * UniSync — Core App Logic
 * Auth management, UI hydration, toast, sidebar
 */

const UniSync = (() => {

  // ── Auth ──────────────────────────────────────────────────

  function getUser() {
    try {
      const u = localStorage.getItem('us_user');
      return u ? JSON.parse(u) : null;
    } catch { return null; }
  }

  function getToken() {
    return localStorage.getItem('us_token') || '';
  }

  function getRefreshToken() {
    return localStorage.getItem('us_refresh_token') || '';
  }

  function setSession(data) {
    if (!data || !data.access_token) return false;
    localStorage.setItem('us_token', data.access_token);
    if (data.refresh_token) {
      localStorage.setItem('us_refresh_token', data.refresh_token);
    }
    if (data.user) {
      localStorage.setItem('us_user', JSON.stringify(data.user));
    }
    return true;
  }

  async function refreshSession() {
    const refreshToken = getRefreshToken();

    try {
      // The server also keeps an HttpOnly refresh cookie after login.
      // So a stale/cleared localStorage token does not immediately kill
      // a valid faculty session.
      const body = refreshToken ? { refresh_token: refreshToken } : {};
      const res = await window.__unisyncNativeFetch('/auth/api/refresh', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
        credentials: 'same-origin',
        cache: 'no-store'
      });
      const data = await res.json().catch(() => ({}));

      if (!res.ok || !data.success || !data.access_token) {
        // Do not wipe the user immediately on transient network failures.
        if (res.status === 401) {
          localStorage.removeItem('us_token');
          localStorage.removeItem('us_refresh_token');
          localStorage.removeItem('us_user');
        }
        return false;
      }
      return setSession(data);
    } catch (e) {
      return false;
    }
  }

  function isLoggedIn() {
    return !!getToken() && !!getUser();
  }

  function requireAuth() {
    if (!isLoggedIn()) {
      window.location.href = '/auth/login';
      return false;
    }
    hydrateUI();
    return true;
  }

  async function logout() {
    try {
      await fetch('/auth/api/logout', { method: 'POST' });
    } catch(e) {}
    localStorage.removeItem('us_token');
    localStorage.removeItem('us_refresh_token');
    localStorage.removeItem('us_user');
    window.location.href = '/auth/login';
  }

  // ── UI Hydration ──────────────────────────────────────────

  function hydrateUI(passedUser = null) {
    const user = passedUser || getUser();
    if (!user) return;

    syncAccountNavigation(user);

    const initial = ((user.full_name || user.email || '?')[0] || '?').toUpperCase();

    const els = {
      sidebarUserName: user.full_name || user.email || 'User',
      sidebarUserRole: user.role      || 'student',
    };
    Object.entries(els).forEach(([id, val]) => {
      const el = document.getElementById(id);
      if (el) el.textContent = val;
    });

    ['sidebarAvatar', 'mobileAvatar'].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.textContent = initial;
    });

    // Role-specific navigation
    const isTeacher = user.role === 'teacher';
    const isStudentRole = user.role === 'student' || user.role === 'cr';
    document.querySelectorAll('.teacher-only').forEach(el => {
      el.classList.toggle('hidden', !isTeacher);
    });
    document.querySelectorAll('.student-only').forEach(el => {
      el.classList.toggle('hidden', !isStudentRole);
    });
    document.querySelectorAll('.faculty-only').forEach(el => {
      el.classList.toggle('hidden', !(isTeacher || user.role === 'admin'));
    });

    // Show admin nav
    if (user.role === 'admin') {
      document.querySelectorAll('.admin-only').forEach(el => {
        el.classList.remove('hidden');
      });
    }
  }

  // ── Verified account / profile routing ────────────────────
  function profilePath(user = getUser()) {
    const role = user?.role || 'student';
    return (role === 'teacher' || role === 'admin') ? '/teachers/profile' : '/auth/profile';
  }

  function openProfile() {
    window.location.href = profilePath();
  }

  function syncAccountNavigation(user = getUser()) {
    const role = user?.role || 'student';
    const isFaculty = role === 'teacher' || role === 'admin';
    const path = isFaculty ? '/teachers/profile' : '/auth/profile';
    const label = isFaculty ? 'Faculty Profile' : 'Student Profile';

    const account = document.getElementById('navAccountProfile');
    const accountLabel = document.getElementById('navAccountLabel');
    if (account) account.setAttribute('href', path);
    if (accountLabel) accountLabel.textContent = label;

    const footerCard = document.getElementById('sidebarUserCard');
    if (footerCard) footerCard.setAttribute('href', path);

    const mobileAvatar = document.getElementById('mobileAvatar');
    if (mobileAvatar) mobileAvatar.setAttribute('href', path);

    const mobileBottomProfile = document.getElementById('mobileBottomProfile');
    if (mobileBottomProfile) mobileBottomProfile.setAttribute('href', path);
  }

  async function syncVerifiedUser() {
    let token = getToken();
    if (!token) {
      const restored = await refreshSession();
      if (!restored) return null;
      token = getToken();
    }

    try {
      const nativeFetch = window.__unisyncNativeFetch || window.fetch.bind(window);
      let res = await nativeFetch('/auth/api/profile', {
        headers: { Authorization: 'Bearer ' + token },
        cache: 'no-store'
      });

      if (res.status === 401) {
        const refreshed = await refreshSession();
        if (!refreshed) return null;
        res = await nativeFetch('/auth/api/profile', {
          headers: { Authorization: 'Bearer ' + getToken() },
          cache: 'no-store'
        });
      }

      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.success || !data.data) return null;

      const current = getUser() || {};
      const verified = { ...current, ...data.data };
      localStorage.setItem('us_user', JSON.stringify(verified));
      hydrateUI(verified);
      return verified;
    } catch (e) {
      return null;
    }
  }

  // Backward-compatible alias used by older templates/scripts.
  function showProfile() {
    openProfile();
  }

  // ── Sidebar ───────────────────────────────────────────────

  function toggleSidebar() {
    const sb = document.getElementById('sidebar');
    const ov = document.getElementById('sidebarOverlay');
    if (!sb) return;
    const isOpen = sb.classList.contains('open');
    if (isOpen) {
      sb.classList.remove('open');
      if (ov) ov.classList.remove('active');
      document.body.style.overflow = '';
    } else {
      sb.classList.add('open');
      if (ov) ov.classList.add('active');
      document.body.style.overflow = 'hidden';
    }
  }


  // ── Scroll-reveal ─────────────────────────────────────────
  function initScrollReveal() {
    const els = document.querySelectorAll('.scroll-reveal');
    if (!els.length) return;
    if (!('IntersectionObserver' in window)) {
      els.forEach(el => el.classList.add('is-visible'));
      return;
    }
    const io = new IntersectionObserver((entries) => {
      entries.forEach(e => {
        if (e.isIntersecting) {
          e.target.classList.add('is-visible');
          io.unobserve(e.target);
        }
      });
    }, { threshold: 0.08, rootMargin: '0px 0px -32px 0px' });
    els.forEach(el => io.observe(el));
  }

  // Close sidebar on mobile nav click
  document.addEventListener('DOMContentLoaded', () => {
    initScrollReveal();

    // Hydrate instantly from local state, then correct it from the verified
    // server profile. This prevents stale student/teacher role navigation.
    hydrateUI();

    document.querySelectorAll('.nav-item').forEach(item => {
      item.addEventListener('click', () => {
        if (window.innerWidth < 769) {
          const sb = document.getElementById('sidebar');
          const ov = document.getElementById('sidebarOverlay');
          if (sb && sb.classList.contains('open')) {
            sb.classList.remove('open');
            if (ov) ov.classList.remove('active');
            document.body.style.overflow = '';
          }
        }
      });
    });

    const accountLink = document.getElementById('navAccountProfile');
    if (accountLink) {
      accountLink.addEventListener('click', (event) => {
        event.preventDefault();
        openProfile();
      });
    }

    const sidebarCard = document.getElementById('sidebarUserCard');
    if (sidebarCard) {
      sidebarCard.addEventListener('click', (event) => {
        event.preventDefault();
        openProfile();
      });
    }

    const mobileBottomProfile = document.getElementById('mobileBottomProfile');
    if (mobileBottomProfile) {
      mobileBottomProfile.addEventListener('click', (event) => {
        event.preventDefault();
        openProfile();
      });
    }

    const mobileAvatar = document.getElementById('mobileAvatar');
    if (mobileAvatar) {
      mobileAvatar.addEventListener('click', (event) => {
        event.preventDefault();
        openProfile();
      });
    }

    syncAccountNavigation();

    syncVerifiedUser().then((verified) => {
      if (verified) {
        hydrateUI(verified);
        syncAccountNavigation(verified);
      }
    });
  });

  // ── Toast ─────────────────────────────────────────────────

  function toast(message, type = 'success', duration = 3500) {
    const container = document.getElementById('toastContainer');
    if (!container) return;

    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.textContent = message;
    container.appendChild(el);

    setTimeout(() => {
      el.style.opacity   = '0';
      el.style.transform = 'translateX(100%)';
      el.style.transition = 'all 0.3s ease';
      setTimeout(() => el.remove(), 310);
    }, duration);
  }


  // ── 12-Hour Time Utilities ────────────────────────────────

  /**
   * Convert 24h "HH:MM" → 12h "12:00 PM"
   */
  function to12h(t24) {
    if (!t24) return '';
    const parts = String(t24).split(':');
    if (parts.length < 2) return t24;
    const h = parseInt(parts[0], 10);
    const m = parseInt(parts[1], 10);
    if (isNaN(h) || isNaN(m)) return t24;
    const period = h < 12 ? 'AM' : 'PM';
    const h12 = h % 12 || 12;
    return `${h12}:${String(m).padStart(2, '0')} ${period}`;
  }

  /**
   * Format a datetime string's time portion to 12h.
   * Handles "HH:MM", "HH:MM:SS", ISO strings.
   */
  function formatTime12h(val) {
    if (!val) return '';
    // If it looks like an ISO or datetime, grab HH:MM
    const match = String(val).match(/(\d{1,2}):(\d{2})/);
    if (match) return to12h(`${match[1].padStart(2,'0')}:${match[2]}`);
    return val;
  }

  // ── Update localStorage user profile ─────────────────────
  function updateStoredUser(patch) {
    try {
      const user = getUser() || {};
      const updated = { ...user, ...patch };
      localStorage.setItem('us_user', JSON.stringify(updated));
      hydrateUI();
    } catch(e) {}
  }

  // ── Global authenticated fetch recovery ─────────────────────
  // API calls can receive 401 when the Supabase access token expires.
  // Refresh once, update localStorage, then transparently retry the request.
  if (!window.__unisyncNativeFetch) {
    window.__unisyncNativeFetch = window.fetch.bind(window);

    window.fetch = async function(input, init) {
      const req = new Request(input, init);
      const url = new URL(req.url, window.location.href);
      const skipRefresh = url.pathname === '/auth/api/refresh' ||
                          url.pathname === '/auth/api/login' ||
                          url.pathname === '/auth/api/register' ||
                          url.pathname === '/auth/api/register-teacher';

      let response = await window.__unisyncNativeFetch(req.clone());

      if (response.status !== 401 || skipRefresh || url.pathname === '/auth/login') {
        return response;
      }

      const refreshed = await refreshSession();
      if (!refreshed) {
        if (url.pathname.startsWith('/faculty/') ||
            url.pathname.startsWith('/teachers/') ||
            url.pathname.startsWith('/classmanagement/')) {
          const next = encodeURIComponent(window.location.pathname + window.location.search);
          window.location.replace('/auth/login?next=' + next);
        }
        return response;
      }

      const headers = new Headers(req.headers);
      headers.set('Authorization', 'Bearer ' + getToken());
      const retry = new Request(req, { headers });
      response = await window.__unisyncNativeFetch(retry);
      return response;
    };
  }

  // ── Public API ────────────────────────────────────────────

  return {
    getUser, getToken, getRefreshToken, setSession, refreshSession, syncVerifiedUser, isLoggedIn, requireAuth,
    logout, hydrateUI, profilePath, openProfile, showProfile, toggleSidebar, toast,
    to12h, formatTime12h, updateStoredUser
  };

})();