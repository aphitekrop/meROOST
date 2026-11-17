import { createHash, randomUUID } from 'node:crypto';
import { readFileSync } from 'node:fs';

export function updateManifest(apk, bytes, webBuild = randomUUID()) {
  if (!Number.isSafeInteger(apk.versionCode) || apk.versionCode < 1 ||
      !['org.meroost.app.beta', 'org.meroost.app'].includes(apk.package) ||
      !['/android/roost-beta.apk', '/android/roost.apk'].includes(apk.apk) ||
      apk.sha256 !== createHash('sha256').update(bytes).digest('hex')) {
    throw new Error('APK metadata is missing or stale: rebuild Android APK first');
  }
  return { schema: 1, webBuild, android: apk };
}

export function androidUpdateManifest() {
  return {
    name: 'roost-android-update-manifest',
    apply: 'build',
    generateBundle() {
      const apk = JSON.parse(readFileSync(new URL('./public/android/apk.json', import.meta.url), 'utf8'));
      const bytes = readFileSync(new URL('./public' + apk.apk, import.meta.url));
      this.emitFile({ type: 'asset', fileName: 'android/update.json', source: JSON.stringify(updateManifest(apk, bytes), null, 2) + '\n' });
    },
  };
}
