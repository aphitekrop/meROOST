package org.meroost.app;

final class ChromeThemeScript {
    static String observe() {
        return """
            (() => {
              if (window.__roostChromeTheme) return;
              window.__roostChromeTheme = true;
              const canvas = document.createElement('canvas');
              canvas.width = canvas.height = 1;
              const ctx = canvas.getContext('2d', { willReadFrequently: true });
              if (!ctx) return;
              let last = '';
              const update = () => {
                const meta = document.querySelector('meta[name="theme-color"]');
                const raw = meta?.content || getComputedStyle(document.documentElement).getPropertyValue('--surface').trim() || '#101a27';
                ctx.fillStyle = '#101a27';
                ctx.fillRect(0, 0, 1, 1);
                ctx.fillStyle = raw;
                ctx.fillRect(0, 0, 1, 1);
                const [r, g, b] = ctx.getImageData(0, 0, 1, 1).data;
                const color = '#' + [r,g,b].map(n => n.toString(16).padStart(2,'0')).join('');
                const native = window.Capacitor?.nativePromise;
                if (color === last || typeof native !== 'function') return;
                last = color;
                window.Capacitor.nativePromise('RoostChrome', 'setTheme', { color }).catch(() => { last = ''; });
              };
              new MutationObserver(update).observe(document.head, { subtree: true, attributes: true, childList: true });
              new MutationObserver(update).observe(document.documentElement, { attributes: true });
              update();
            })();
            """;
    }
}
