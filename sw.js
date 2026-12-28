/* 오프라인 저장.
   앱 화면(SHELL)은 버전마다 새 저장분: 저장분으로 바로 띄우고 뒤에서 새 버전을 받아 둠.
   그림·음성은 버전이 바뀌어도 안 지우는 저장분(gym-media)에 있음. 채우고 바꾸는 일은 앱(extra.js Media)이 함. */
const VERSION = 'v53';
const CACHE = `gym-${VERSION}`;
const MEDIA = 'gym-media';
const SHELL = ['./', './index.html', './manifest.webmanifest', './icons/icon-192.png', './icons/icon-512.png', './icons/icon.svg'];

self.addEventListener('install', (e) => {
  // reload: 브라우저가 10분 들고 있는 옛 화면 말고 서버에서 새로 받음
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL.map((u) => new Request(u, { cache: 'reload' })))).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE && k !== MEDIA).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (url.origin !== self.location.origin || e.request.method !== 'GET') return;
  if (url.searchParams.has('dl')) return;  // 미리 받기는 그냥 통과(오래 붙잡으면 새 버전 적용이 늦어짐)
  if (/\/(img|voice)\//.test(url.pathname)) {
    e.respondWith(caches.open(MEDIA).then((c) => c.match(url.origin + url.pathname)).then((hit) => hit || fetch(e.request)));
    return;
  }
  e.respondWith(caches.open(CACHE).then((c) => c.match(e.request, { ignoreSearch: true }).then((cached) => {
    const network = fetch(e.request).then((res) => {
      if (res.status === 200) c.put(e.request, res.clone());
      return res;
    }).catch(() => cached || Response.error());
    return cached || network;
  })));
});

// 운동 중 알림을 누르면 열려 있는 앱 창으로 돌아감(없으면 새로 염)
self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((cs) => {
    const c = cs.find((x) => x.url.startsWith(self.registration.scope));
    return c ? c.focus() : self.clients.openWindow('./');
  }));
});
