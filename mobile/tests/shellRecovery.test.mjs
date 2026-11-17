import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import { scripts } from '../scripts/export-recovery-test.mjs';

test('old Roost worker is unregistered, only shell caches removed, then reloads once', async () => {
  const removed = [], unregistered = [];
  let reloads = 0, storageAccess = 0;
  const make = (path) => ({ active: { scriptURL: 'https://meroost.duckdns.org' + path }, unregister: async () => { unregistered.push(path); return true; } });
  const context = vm.createContext({ URL, window: {}, navigator: { serviceWorker: { getRegistrations: async () => [make('/sw.js'), make('/other-worker.js')] } },
    caches: { keys: async () => ['shell-v8', 'assets-v8', 'unrelated'], delete: async key => removed.push(key) },
    location: { origin: 'https://meroost.duckdns.org', reload: () => reloads++ } });
  context.window = context;
  Object.defineProperty(context.window, 'localStorage', { get() { storageAccess++; throw Error('Must not touch account storage'); } });
  Object.defineProperty(context.window, 'indexedDB', { get() { storageAccess++; throw Error('Must not touch chat keys'); } });
  await vm.runInContext(scripts[1], context);
  await vm.runInContext(scripts[1], context);
  assert.deepEqual(unregistered, ['/sw.js']);
  assert.deepEqual(removed, ['shell-v8', 'assets-v8']);
  assert.equal(reloads, 1);
  assert.equal(storageAccess, 0);
});

test('without Roost worker, cleans caches but does not loop or reload', async () => {
  const context = vm.createContext({ window: {}, navigator: {}, location: { reload: () => { throw Error('unexpected reload'); } } });
  await vm.runInContext(scripts[1], context);
});

test('Android blocks future PWA worker registration', async () => {
  const context = vm.createContext({ navigator: { serviceWorker: { register: () => { throw Error('must be replaced'); } } }, Promise, Error });
  vm.runInContext(scripts[0], context);
  await assert.rejects(context.navigator.serviceWorker.register('/sw.js'));
});
