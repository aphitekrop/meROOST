import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { updateManifest } from '../buildUpdates.js';
const bytes = Buffer.from('test apk');
const apk = { package: 'org.meroost.app.beta', versionCode: 2, apk: '/android/roost-beta.apk', sha256: createHash('sha256').update(bytes).digest('hex') };
test('each build gets a new identifier without changing APK version', () => {
  const a = updateManifest(apk, bytes), b = updateManifest(apk, bytes);
  assert.notEqual(a.webBuild, b.webBuild);
  assert.equal(a.android.versionCode, 2);
});
test('stale or invalid APK metadata cannot announce an update', () => {
  assert.throws(() => updateManifest(apk, Buffer.from('different apk')));
  assert.throws(() => updateManifest({ ...apk, versionCode: -1 }, bytes));
  assert.throws(() => updateManifest({ ...apk, apk: 'https://example.com/app.apk' }, bytes));
});
