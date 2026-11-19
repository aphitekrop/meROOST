import test from 'node:test';
import assert from 'node:assert/strict';
import { readSearchHistory, rememberSearch, forgetSearch } from './searchHistory.js';

test('history stays local to each account, deduplicates and can be removed', () => {
  const old = Object.getOwnPropertyDescriptor(globalThis, 'localStorage');
  const data = new Map();
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    getItem: key => data.get(key) ?? null, setItem: (key, value) => data.set(key, value),
  } });
  try {
    rememberSearch(1, ' #Коты '); rememberSearch(1, 'музыка');
    assert.deepEqual(rememberSearch(1, '#коты'), ['#коты', 'музыка']);
    assert.deepEqual(readSearchHistory(2), []);
    assert.deepEqual(forgetSearch(1, '#коты'), ['музыка']);
    for (let n = 0; n < 20; n++) rememberSearch(1, `запрос ${n}`);
    assert.equal(readSearchHistory(1).length, 12);
    assert.equal(readSearchHistory(1)[0], 'запрос 19');
    data.set('roost.search.posts.1', 'broken JSON');
    assert.deepEqual(readSearchHistory(1), []);
    data.set('roost.search.posts.1', JSON.stringify([null, 42, '', 'нормальный']));
    assert.deepEqual(readSearchHistory(1), ['нормальный']);
    assert.deepEqual(readSearchHistory(null), []);
    globalThis.localStorage.getItem = () => { throw new Error('Storage denied'); };
    globalThis.localStorage.setItem = () => { throw new Error('Storage denied'); };
    assert.deepEqual(rememberSearch(1, 'локально'), ['локально']);
  } finally {
    if (old) Object.defineProperty(globalThis, 'localStorage', old);
    else delete globalThis.localStorage;
  }
});
