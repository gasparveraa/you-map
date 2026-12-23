// Trace Map: guarda la app y el mapa en el móvil para que abra rápido y funcione con mala cobertura.
const V = 'youmap-v84';
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(
  caches.keys().then(ks => Promise.all(ks.filter(k => k !== V).map(k => caches.delete(k)))).then(() => self.clients.claim())
));
self.addEventListener('fetch', e => {
  const r = e.request, u = new URL(r.url);
  if (r.method !== 'GET' || u.origin !== location.origin) return;
  if (u.pathname.includes('/web/')) return; // la web de la lista de espera va aparte
  const page = r.mode === 'navigate' || u.pathname.endsWith('/') || u.pathname.endsWith('.html') || u.pathname.endsWith('/config.js') || u.pathname.endsWith('/lib/almacen.js'); // config.js: siempre el más nuevo (la clave puede cambiar); almacen.js: siempre a la par que la página (guarda los datos)
  if (page) {
    // la página, siempre la más nueva si hay internet
    e.respondWith(fetch(r).then(res => { const c = res.clone(); caches.open(V).then(k => k.put(r, c)); return res; }).catch(() => caches.match(r)));
  } else {
    // mapa, datos, iconos y librerías: desde el móvil si ya están guardados
    e.respondWith(caches.match(r).then(hit => hit || fetch(r).then(res => { if (res.ok) { const c = res.clone(); caches.open(V).then(k => k.put(r, c)); } return res; })));
  }
});
