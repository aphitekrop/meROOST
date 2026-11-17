import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const origin = new URL(process.env.ROOST_SERVER_URL || 'https://meroost.duckdns.org');
if (origin.protocol !== 'https:' || origin.username || origin.password || origin.pathname !== '/' || origin.search || origin.hash) {
  throw new Error('ROOST_SERVER_URL: нужен HTTPS origin без пути, пароля и параметров');
}
const configPath = resolve(root, 'capacitor.config.json');
const config = JSON.parse(readFileSync(configPath));
config.server.url = origin.origin;
writeFileSync(configPath, JSON.stringify(config, null, 2) + '\n');
const template = readFileSync(resolve(root, '../deploy/error-pages/503.html'), 'utf8');
const offline = template.replace(/<script>[\s\S]*?<\/script>/, `<script>document.querySelector('.button').addEventListener('click', event => { event.preventDefault(); location.replace(${JSON.stringify(origin.origin)}); });</script>`)
  .replace('HTTP 503', 'ROOST · OFFLINE').replaceAll('Roost временно недоступен', 'Нет связи с Roost')
  .replace('Попробуйте вернуться через несколько минут.', 'Проверьте подключение к интернету и попробуйте снова.');
writeFileSync(resolve(root, 'web/offline.html'), offline.replace(/[ \t]+$/gm, ''));
console.log('Android server:', origin.origin);
