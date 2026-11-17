package org.meroost.app;

/** Only disposable Roost PWA caches are removed, never account or chat storage. */
final class ShellRecovery {
    static String blockRegistration() {
        return """
            (() => {
              const sw = navigator.serviceWorker;
              if (sw) {
                try { sw.register = () => Promise.reject(new Error('PWA worker is disabled in Roost Android')); }
                catch (_) {}
              }
            })();
            """;
    }

    static String cleanup() {
        return """
            (async () => {
              if (window.__roostShellRecovery) return;
              window.__roostShellRecovery = true;
              const sw = navigator.serviceWorker;
              let removed = false;
              if (sw) {
                const registrations = await sw.getRegistrations();
                for (const registration of registrations) {
                  const workers = [registration.active, registration.waiting, registration.installing];
                  if (workers.some(worker => worker && new URL(worker.scriptURL).origin === location.origin
                      && new URL(worker.scriptURL).pathname === '/sw.js')) {
                    removed = (await registration.unregister()) || removed;
                  }
                }
              }
              if ('caches' in window) {
                for (const key of await caches.keys()) {
                  if (key.startsWith('shell-') || key.startsWith('assets-')) await caches.delete(key);
                }
              }
              if (removed) location.reload();
            })().catch(() => {});
            """;
    }
}
