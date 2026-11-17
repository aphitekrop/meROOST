// Service worker — «фоновая часть» приложения. Работает, даже когда сайт закрыт:
//  • принимает push-уведомления и показывает их;
//  • хранит оболочку сайта, чтобы приложение открывалось мгновенно и без сети.
// Запросы к /api/ никогда не кешируются: лента и сообщения всегда свежие.

const VERSION = "v10"; // меняйте при обновлении иконок и оболочки
const SHELL = `shell-${VERSION}`;
const ASSETS = `assets-${VERSION}`;
const SHELL_FILES = ["/", "/manifest.webmanifest", "/icons/logo.svg", "/icons/icon-192.png", "/icons/badge-96.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(SHELL).then((c) => c.addAll(SHELL_FILES)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== SHELL && k !== ASSETS).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== self.location.origin || url.pathname.startsWith("/api/")) return;

  // Страницы: сначала сеть (свежая версия), без сети — сохранённая оболочка
  if (req.mode === "navigate") {
    event.respondWith(
      fetch(req, { cache: "no-cache" })
        .then((res) => {
          if (res.ok && !url.pathname.startsWith("/errors/") && !url.pathname.startsWith("/android/")) {
            const copy = res.clone();
            caches.open(SHELL).then((c) => c.put("/", copy));
          }
          return res;
        })
        .catch(() => caches.match("/"))
    );
    return;
  }

  // Файлы сборки (/assets/…-хеш.js) не меняются — берём из кеша
  if (url.pathname.startsWith("/assets/") || url.pathname.startsWith("/icons/")) {
    event.respondWith(
      caches.match(req).then(
        (hit) =>
          hit ||
          fetch(req).then((res) => {
            if (res.ok) {
              const copy = res.clone();
              caches.open(ASSETS).then((c) => c.put(req, copy));
            }
            return res;
          })
      )
    );
  }
});

// ---------- Push-уведомления ----------

self.addEventListener("push", (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch {
    data = { title: "Roost", body: event.data ? event.data.text() : "" };
  }
  event.waitUntil(
    self.registration.showNotification(data.title || "Roost", {
      body: data.body || "",
      icon: "/icons/icon-192.png",
      badge: "/icons/badge-96.png",
      tag: data.tag, // новое сообщение из того же чата заменяет старое уведомление
      renotify: Boolean(data.tag),
      data: { url: data.url || "/" },
      lang: "ru",
    })
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = new URL(event.notification.data?.url || "/", self.location.origin).href;
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(async (wins) => {
      // Уже открыто приложение — переходим в нём, а не открываем второе окно
      for (const win of wins) {
        if (new URL(win.url).origin === self.location.origin) {
          await win.focus();
          win.postMessage({ type: "navigate", url: new URL(url).pathname });
          return;
        }
      }
      return self.clients.openWindow(url);
    })
  );
});
