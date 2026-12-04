/**
 * UniSync Service Worker v4.3
 *
 * KEY CHANGES:
 *  - Push event handler: fires even when app is CLOSED / screen OFF
 *  - /bus/ and /holidays/ added to dynamic (network-only) prefixes
 *  - notificationclick routes user to the correct URL
 */

const CACHE_VERSION = 'v4.7-faculty-management-final';
const CACHE_NAME    = 'unisync-' + CACHE_VERSION;
const OFFLINE_URL   = '/offline';

// Critical pages that are safe to reuse during a temporary Vercel/function failure.
// Their HTML can still load fresh API data once the server recovers.
const RECOVERY_PAGES = [
  '/dashboard',
  '/academic/routine',
  '/auth/login',
  '/auth/profile',
  '/teachers/profile',
  '/faculty/manage',
];

const PRECACHE = [
  '/offline',
  '/manifest.json',
  '/static/css/style.css',
  '/static/js/main.js',
];

// ── Install ─────────────────────────────────────────────────────
self.addEventListener('install', function (e) {
  e.waitUntil(
    caches.open(CACHE_NAME).then(function (cache) {
      return Promise.allSettled(
        PRECACHE.map(function (url) {
          return cache.add(url).catch(function () {});
        })
      );
    }).then(function () {
      // Carry forward already-cached critical pages before old caches are removed.
      // This makes the new SW immediately useful as a recovery layer.
      return caches.open(CACHE_NAME).then(function (cache) {
        return Promise.all(
          RECOVERY_PAGES.map(function (url) {
            return caches.match(url).then(function (existing) {
              if (existing) return cache.put(url, existing.clone());
            }).catch(function () {});
          })
        );
      });
    }).then(function () { return self.skipWaiting(); })
  );
});

// ── Activate ─────────────────────────────────────────────────────
self.addEventListener('activate', function (e) {
  e.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(
        keys.filter(function (k) { return k !== CACHE_NAME; })
            .map(function (k)   { return caches.delete(k); })
      );
    }).then(function () { return self.clients.claim(); })
  );
});

// ── Fetch ─────────────────────────────────────────────────────────
var NETWORK_ONLY_PREFIXES = [
  '/api/', '/auth/', '/academic/', '/productivity/',
  '/campus/', '/admin/', '/guest/', '/planner/', '/notices/',
  '/classmanagement/', '/exams/', '/teachers/', '/push/',
  '/bus/', '/holidays/',
];

self.addEventListener('fetch', function (e) {
  var req  = e.request;
  var path = new URL(req.url).pathname;

  if (req.method !== 'GET') return;
  if (!req.url.startsWith(self.location.origin)) return;

  // Core authentication JavaScript must update quickly. Use network-first
  // so stale browser cache cannot keep an old auth/session implementation alive.
  if (path === '/static/js/main.js') {
    e.respondWith(networkFirst(req)); return;
  }

  // Other static assets → Cache First
  if (path.startsWith('/static/') || path === '/manifest.json') {
    e.respondWith(cacheFirst(req)); return;
  }

  // Dynamic routes → Network Only
  if (NETWORK_ONLY_PREFIXES.some(function (p) { return path.startsWith(p); })) {
    e.respondWith(fetch(req)); return;
  }

  // Navigation → Network first, but recover from Vercel/serverless 5xx errors.
  if (req.mode === 'navigate') {
    e.respondWith(networkWithRecovery(req)); return;
  }

  e.respondWith(networkFirst(req));
});

function cacheFirst(req) {
  return caches.match(req).then(function (c) {
    if (c) return c;
    return fetch(req).then(function (res) {
      if (res && res.status === 200)
        caches.open(CACHE_NAME).then(function (cache) { cache.put(req, res.clone()); });
      return res;
    });
  });
}

function networkFirst(req) {
  return fetch(req).then(function (res) {
    if (res && res.status === 200)
      caches.open(CACHE_NAME).then(function (cache) { cache.put(req, res.clone()); });
    return res;
  }).catch(function () { return caches.match(req); });
}

function networkWithRecovery(req) {
  return fetch(req).then(function (res) {
    // Cache successful navigation responses for future recovery.
    if (res && res.status === 200) {
      caches.open(CACHE_NAME).then(function (cache) {
        cache.put(req, res.clone());
      }).catch(function () {});
      return res;
    }

    // A 5xx response does not reject fetch(), so handle it explicitly.
    if (res && res.status >= 500 && res.status <= 599) {
      return recoveryResponse(req, 'server');
    }

    return res;
  }).catch(function () {
    return recoveryResponse(req, 'network');
  });
}

function recoveryResponse(req, reason) {
  return caches.match(req).then(function (cached) {
    if (cached) return cached;

    return caches.match(OFFLINE_URL).then(function (offline) {
      if (offline) return offline;

      var message = reason === 'server'
        ? 'UniSync server is temporarily unavailable. Retrying automatically…'
        : 'Network connection is unavailable. Retrying automatically…';

      return new Response(
        '<!DOCTYPE html><html lang="en"><head>'
        + '<meta charset="utf-8">'
        + '<meta name="viewport" content="width=device-width,initial-scale=1">'
        + '<meta http-equiv="refresh" content="8">'
        + '<title>UniSync — Reconnecting</title></head>'
        + '<body style="font-family:system-ui,sans-serif;text-align:center;padding:3rem;background:#FCF5E8;color:#3C2A21">'
        + '<div style="max-width:420px;margin:12vh auto">'
        + '<h2>🔄 UniSync is reconnecting</h2>'
        + '<p>' + message + '</p>'
        + '<p style="opacity:.7;font-size:.9rem">Please keep this page open for a moment.</p>'
        + '<button onclick="location.reload()" style="margin-top:1rem;padding:.75rem 1.2rem;border:0;border-radius:10px;background:#3C2A21;color:#fff;font-weight:700">Retry now</button>'
        + '</div></body></html>',
        { status: 200, headers: { 'Content-Type': 'text/html;charset=utf-8' } }
      );
    });
  });
}

// ── Background Sync ───────────────────────────────────────────────
self.addEventListener('sync', function (e) {
  if (e.tag === 'sync-pending-tasks' || e.tag === 'sync-attendance') {
    e.waitUntil(
      self.clients.matchAll({ type: 'window' }).then(function (clients) {
        clients.forEach(function (c) { c.postMessage({ type: 'SW_SYNC', tag: e.tag }); });
      })
    );
  }
});

// ── Push Notification ─────────────────────────────────────────────
// Fires even when the app is CLOSED and the screen is OFF.
// Server triggers this via core/push.py → pywebpush → VAPID.
self.addEventListener('push', function (e) {
  if (!e.data) return;

  var payload;
  try   { payload = e.data.json(); }
  catch { payload = { title: 'UniSync', body: e.data.text(), url: '/notices/' }; }

  var title = payload.title  || 'UniSync';
  var body  = payload.body   || 'নতুন আপডেট আছে।';
  var url   = payload.url    || '/notices/';
  var icon  = payload.icon   || '/static/icons/icon-192x192.png';
  var badge = payload.badge  || '/static/icons/badge-72x72.png';
  var tag   = payload.tag    || 'unisync-' + Date.now();

  e.waitUntil(
    self.registration.showNotification(title, {
      body:               body,
      icon:               icon,
      badge:              badge,
      tag:                tag,
      data:               { url: url, notice_id: payload.notice_id || '' },
      vibrate:            [200, 80, 200],
      renotify:           true,
      requireInteraction: false,
      actions: [
        { action: 'view',    title: '👁 View' },
        { action: 'dismiss', title: '✕ OK' },
      ],
    })
  );
});

// ── Notification click ────────────────────────────────────────────
self.addEventListener('notificationclick', function (e) {
  e.notification.close();
  if (e.action === 'dismiss') return;

  var target = (e.notification.data && e.notification.data.url)
    ? e.notification.data.url : '/notices/';

  e.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true })
      .then(function (clients) {
        for (var i = 0; i < clients.length; i++) {
          var c = clients[i];
          if ('focus' in c) {
            c.focus();
            if ('navigate' in c) c.navigate(target);
            return;
          }
        }
        if (self.clients.openWindow) return self.clients.openWindow(target);
      })
  );
});

// ── Push subscription change ──────────────────────────────────────
self.addEventListener('pushsubscriptionchange', function (e) {
  e.waitUntil(
    self.registration.pushManager.subscribe(e.oldSubscription.options)
      .then(function (newSub) {
        return self.clients.matchAll({ type: 'window' }).then(function (clients) {
          clients.forEach(function (c) {
            c.postMessage({ type: 'PUSH_SUBSCRIPTION_CHANGED', subscription: newSub.toJSON() });
          });
        });
      }).catch(function () {})
  );
});

// ── Message ───────────────────────────────────────────────────────
self.addEventListener('message', function (e) {
  if (!e.data) return;
  if (e.data.type === 'SKIP_WAITING') self.skipWaiting();
  if (e.data.type === 'CLEAR_CACHE') {
    caches.keys().then(function (keys) {
      return Promise.all(keys.map(function (k) { return caches.delete(k); }));
    }).then(function () {
      if (e.source) e.source.postMessage({ type: 'CACHE_CLEARED' });
    });
  }
});