import { spawnSync } from 'node:child_process';
import { mkdirSync, copyFileSync, writeFileSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { resolve, dirname } from 'node:path';
import { createHash } from 'node:crypto';
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const mode = process.argv[2];
if (!['beta', 'release'].includes(mode)) throw new Error('Use beta or release');
if (mode === 'release' && ['ROOST_KEYSTORE', 'ROOST_STORE_PASSWORD', 'ROOST_KEY_ALIAS', 'ROOST_KEY_PASSWORD'].some((k) => !process.env[k])) {
  throw new Error('Release requires your own signing key; see docs/ANDROID.md');
}
function run(command, args, cwd = root) {
  const result = spawnSync(command, args, { cwd, stdio: 'inherit', shell: process.platform === 'win32' });
  if (result.status !== 0) process.exit(result.status || 1);
}
run(process.execPath, ['scripts/configure.mjs']);
run(process.platform === 'win32' ? 'npx.cmd' : 'npx', ['cap', 'sync', 'android']);
run(process.platform === 'win32' ? 'gradlew.bat' : './gradlew', [mode === 'beta' ? 'assembleDebug' : 'assembleRelease', 'testDebugUnitTest', 'lint', '--no-daemon'], resolve(root, 'android'));
const versionCode = Number(process.env.ROOST_VERSION_CODE || 7);
if (!Number.isSafeInteger(versionCode) || versionCode < 1) throw new Error('Invalid ROOST_VERSION_CODE');
const variant = mode === 'beta' ? 'debug' : 'release';
const out = resolve(root, '../frontend/public/android');
mkdirSync(out, { recursive: true });
const name = mode === 'beta' ? 'roost-beta.apk' : 'roost.apk';
copyFileSync(resolve(root, `android/app/build/outputs/apk/${variant}/app-${variant}.apk`), resolve(out, name));
const sha = createHash('sha256').update(readFileSync(resolve(out, name))).digest('hex');
writeFileSync(resolve(out, name + '.sha256'), `${sha}  ${name}\n`);
writeFileSync(resolve(out, 'apk.json'), JSON.stringify({ package: mode === 'beta' ? 'org.meroost.app.beta' : 'org.meroost.app', versionCode, versionName: mode === 'beta' ? '0.3-beta' : '0.3', apk: '/android/' + name, sha256: sha }, null, 2) + '\n');
console.log('APK:', resolve(out, name), '\nSHA256:', sha);
