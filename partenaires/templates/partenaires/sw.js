// Service worker de « Partenaire club » : affiche les notifications de nouveaux messages.
self.addEventListener('install', function () { self.skipWaiting(); });
self.addEventListener('activate', function (e) { e.waitUntil(self.clients.claim()); });

self.addEventListener('push', function (e) {
  var d = {};
  try { d = e.data ? e.data.json() : {}; } catch (err) { d = {texte: e.data.text()}; }
  e.waitUntil(
    self.clients.matchAll({type: 'window', includeUncontrolled: true}).then(function (fenetres) {
      fenetres.forEach(function (f) { f.postMessage({type: 'nouveau-message'}); });
      return self.registration.showNotification(d.titre || 'Partenaire club', {
        body: d.texte || '', tag: d.tag, renotify: true, data: {url: d.url || '/partenaires/messages/'},
        icon: '/static/partenaires/icone-192.png', badge: '/static/partenaires/badge-96.png', lang: 'fr'
      });
    })
  );
});

self.addEventListener('notificationclick', function (e) {
  e.notification.close();
  var url = new URL(e.notification.data.url, self.location.origin).href;
  e.waitUntil(
    self.clients.matchAll({type: 'window', includeUncontrolled: true}).then(function (fenetres) {
      var f = fenetres.filter(function (w) { return 'navigate' in w; })[0];
      if (!f) return self.clients.openWindow(url);
      return f.focus().then(function (w) { return w.navigate(url); }).catch(function () { return self.clients.openWindow(url); });
    })
  );
});
