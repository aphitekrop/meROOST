import { nativePushState, enableNativePush, disableNativePush, syncNativePush } from "./nativePush.js";
// Приложение на телефоне (PWA): установка иконкой и push-уведомления.
import { useEffect, useState } from "react";
import { isAndroidApp } from "./native.js";
import { api } from "./api.js";

const ua = navigator.userAgent;
export const isIOS = /iPhone|iPad|iPod/.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
export const isStandalone = () =>
  window.matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
export const pushSupported = () =>
  isAndroidApp() || ("serviceWorker" in navigator && "PushManager" in window && "Notification" in window);

// ---------- Service worker ----------

let registration = null;

export function registerServiceWorker() {
  if (isAndroidApp()) return;
  if (!("serviceWorker" in navigator)) return;
  if (import.meta.env.DEV) {
    if (["localhost", "127.0.0.1", "[::1]"].includes(location.hostname)) {
      navigator.serviceWorker.getRegistrations().then(async (regs) => {
        for (const reg of regs) {
          const script = reg.active?.scriptURL || reg.waiting?.scriptURL || reg.installing?.scriptURL;
          if (script && new URL(script).pathname === "/sw.js") await reg.unregister();
        }
        if ("caches" in window) {
          for (const key of await caches.keys()) {
            if (key.startsWith("shell-") || key.startsWith("assets-")) await caches.delete(key);
          }
        }
      }).catch((e) => console.warn("Не удалось отключить локальный кеш Roost", e));
    }
    return;
  }
  if (!import.meta.env.PROD) return; // в разработке не мешаем кешем
  window.addEventListener("load", () => {
    navigator.serviceWorker
      .register("/sw.js")
      .then((reg) => {
        registration = reg;
      })
      .catch((e) => console.warn("Service worker не зарегистрирован", e));
  });
}

// Клик по уведомлению, когда приложение уже открыто: перейти на нужную страницу
export function useNotificationClicks(navigate) {
  useEffect(() => {
    if (!("serviceWorker" in navigator)) return;
    const onMessage = (e) => {
      if (e.data?.type === "navigate" && typeof e.data.url === "string" && e.data.url.startsWith("/")) {
        navigate(e.data.url);
      }
    };
    navigator.serviceWorker.addEventListener("message", onMessage);
    return () => navigator.serviceWorker.removeEventListener("message", onMessage);
  }, [navigate]);
}

async function getRegistration() {
  if (registration) return registration;
  if (!("serviceWorker" in navigator)) return null;
  registration = await navigator.serviceWorker.getRegistration();
  return registration;
}

// ---------- Установка «на экран» ----------

let installEvent = null;
const installListeners = new Set();
window.addEventListener("beforeinstallprompt", (e) => {
  // Chrome/Android/Яндекс: браузер готов установить приложение — показываем свою кнопку
  e.preventDefault();
  installEvent = e;
  installListeners.forEach((fn) => fn());
});
window.addEventListener("appinstalled", () => {
  installEvent = null;
  installListeners.forEach((fn) => fn());
});

export function useInstall() {
  const [, rerender] = useState(0);
  useEffect(() => {
    const fn = () => rerender((n) => n + 1);
    installListeners.add(fn);
    return () => installListeners.delete(fn);
  }, []);
  return {
    installed: isStandalone(),
    canPrompt: Boolean(installEvent),
    async prompt() {
      if (!installEvent) return false;
      installEvent.prompt();
      const { outcome } = await installEvent.userChoice;
      installEvent = null;
      installListeners.forEach((fn) => fn());
      return outcome === "accepted";
    },
  };
}

// ---------- Push ----------

function keyToBytes(base64url) {
  const padded = (base64url + "=".repeat((4 - (base64url.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
  return Uint8Array.from(atob(padded), (c) => c.charCodeAt(0));
}

export async function currentSubscription() {
  if (isAndroidApp()) return nativePushState();
  const reg = await getRegistration();
  return reg ? reg.pushManager.getSubscription() : null;
}

// Включить push на этом устройстве. Вызывать только по нажатию кнопки:
// браузеры (особенно iPhone) спрашивают разрешение лишь в ответ на действие человека.
export async function enablePush() {
  if (isAndroidApp()) return enableNativePush();
  if (!pushSupported()) throw new Error("Этот браузер не поддерживает push-уведомления");
  if (isIOS && !isStandalone()) {
    throw new Error("На iPhone уведомления работают только в установленном приложении — сначала добавьте сайт на экран «Домой»");
  }
  const permission = await Notification.requestPermission();
  if (permission !== "granted") {
    throw new Error("Уведомления запрещены в настройках браузера для этого сайта");
  }
  const reg = (await getRegistration()) || (await navigator.serviceWorker.ready);
  if (!reg) throw new Error("Приложение ещё загружается, попробуйте через пару секунд");
  const { public_key, enabled } = await api.pushKey();
  if (!enabled) throw new Error("Push-уведомления выключены на сервере");
  let sub = await reg.pushManager.getSubscription();
  if (!sub) {
    sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyToBytes(public_key) });
  }
  await api.pushSubscribe(sub.toJSON());
  return sub;
}

export async function disablePush() {
  if (isAndroidApp()) return disableNativePush();
  const sub = await currentSubscription();
  if (!sub) return;
  await api.pushUnsubscribe(sub.endpoint).catch(() => {});
  await sub.unsubscribe();
}

// После входа: если на устройстве уже есть подписка — привязываем её к этому аккаунту
export async function syncPush() {
  try {
    if (isAndroidApp()) return await syncNativePush();
    if (!pushSupported() || Notification.permission !== "granted") return;
    const sub = await currentSubscription();
    if (sub) await api.pushSubscribe(sub.toJSON());
  } catch {
    /* не критично */
  }
}

// Перед выходом (пока токен ещё действует): чтобы на устройство не приходили
// уведомления аккаунта, из которого вышли
export async function forgetPushOnLogout() {
  try {
    if (isAndroidApp()) return await disableNativePush();
    const sub = await currentSubscription();
    if (sub) await api.pushUnsubscribe(sub.endpoint);
  } catch {
    /* сервер недоступен — не мешаем выходу */
  }
}
