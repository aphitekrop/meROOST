import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import { readFileSync } from 'node:fs';
const script = readFileSync(new URL('../android/app/src/main/java/org/meroost/app/ChromeThemeScript.java', import.meta.url), 'utf8').match(/return """\n([\s\S]*?)\n\s*""";/)[1];
function setup(initial) {
  const calls = [], observers = [];
  const meta = { content: initial };
  const ctx = { fillStyle: '', fillRect() {}, getImageData() {
    const hex = this.fillStyle.replace('#', '');
    return { data: [parseInt(hex.slice(0,2),16), parseInt(hex.slice(2,4),16), parseInt(hex.slice(4,6),16), 255] };
  } };
  const context = vm.createContext({ window: { Capacitor: { nativePromise: async (plugin, method, args) => calls.push({plugin, method, color: args.color}) } },
    document: { createElement: () => ({ getContext: () => ctx }), querySelector: () => meta, documentElement: {}, head: {} },
    MutationObserver: class { constructor(callback) { observers.push(callback); } observe() {} },
    getComputedStyle: () => ({ getPropertyValue: () => '' }) });
  vm.runInContext(script, context);
  return {context, calls, observers, meta};
}
test('Android receives theme changes once, without adding observers repeatedly', () => {
  const s = setup('#100b24');
  assert.equal(s.calls[0].color, '#100b24');
  assert.equal(s.calls[0].plugin, 'RoostChrome');
  s.meta.content = '#ffffff';
  s.observers[0]();
  s.observers[1]();
  vm.runInContext(script, s.context);
  assert.deepEqual(s.calls.map(x => x.color), ['#100b24', '#ffffff']);
  assert.equal(s.observers.length, 2);
});
test('missing page theme uses Roost fallback', () => {
  const s = setup('');
  assert.equal(s.calls[0].color, '#101a27');
});
