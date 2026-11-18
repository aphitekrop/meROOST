import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

function viewport() {
  const properties = new Map();
  const root = { dataset: {}, style: { setProperty: (k,v) => properties.set(k,v), removeProperty: k => properties.delete(k) } };
  const events = new Map();
  const listen = (name, fn) => events.set(name, fn);
  const visual = { height: 844, width: 390, scale: 1, offsetTop: 0, addEventListener: listen };
  const window = { innerHeight: 844, innerWidth: 390, visualViewport: visual, addEventListener: listen };
  const document = { documentElement: root, activeElement: null, addEventListener: listen };
  vm.runInNewContext(readFileSync(new URL('../src/chatViewport.js', import.meta.url), 'utf8'), {
    window, document, requestAnimationFrame: fn => { fn(); return 1; }, cancelAnimationFrame() {},
    setTimeout: () => 1, clearTimeout() {},
  });
  return { window, document, root, visual, properties, update: () => events.get('resize')() };
}

test('browser keyboard shrinks chat and restores it after closing', () => {
  const v = viewport();
  v.document.activeElement = { matches: () => true };
  v.visual.height = 440; v.visual.offsetTop = 20; v.update();
  assert.equal(v.root.dataset.kb, '1');
  assert.equal(v.properties.get('--vvh'), '440px');
  assert.equal(v.properties.get('--vvt'), '20px');
  v.document.activeElement = null; v.visual.height = 844; v.update();
  assert.equal(v.root.dataset.kb, undefined);
  assert.equal(v.properties.size, 0);
});

test('Android resizing the entire WebView still identifies the keyboard', () => {
  const v = viewport();
  v.document.activeElement = { matches: () => true };
  v.window.innerHeight = v.visual.height = 420; v.update();
  assert.equal(v.root.dataset.kb, '1');
  assert.equal(v.properties.get('--vvh'), '420px');
  v.document.activeElement = null; v.window.innerHeight = v.visual.height = 844; v.update();
  assert.equal(v.root.dataset.kb, undefined);
});

test('zoom, browser chrome and rotation do not leave stale keyboard dimensions', () => {
  const v = viewport();
  v.visual.height = 700; v.update();
  assert.equal(v.root.dataset.kb, undefined);
  v.document.activeElement = { matches: () => true }; v.visual.height = 400; v.update();
  assert.equal(v.root.dataset.kb, '1');
  v.visual.scale = 2; v.update();
  assert.equal(v.root.dataset.kb, undefined); assert.equal(v.properties.size, 0);
  v.visual.scale = 1; v.window.innerWidth = 844; v.window.innerHeight = v.visual.height = 390; v.update();
  assert.equal(v.root.dataset.kb, undefined);
});
