"""Package source and built frontend, respecting Git exclusions (especially Android caches/keys)."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import hashlib
import json
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
secret = re.compile(rb'(?:gh[pousr]_[A-Za-z0-9]{20,}|sk-(?:or-v1-)?[A-Za-z0-9_-]{24,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)')
names = set(subprocess.check_output(['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z'], cwd=ROOT).decode().split('\0'))
entries = []
for name in sorted(names):
    if not name or name.startswith('downloads/'):
        continue
    path = ROOT / name
    if not path.is_file() or path.is_symlink():
        continue
    if path.name in ('.env', 'vapid.json', 'local.properties') or path.suffix in ('.jks', '.keystore', '.db', '.sqlite', '.sqlite3', '.log', '.pyc'):
        raise ValueError(f'Private file in candidate list: {name}')
    data = path.read_bytes()
    if secret.search(data):
        raise ValueError(f'Possible secret: {name}')
    entries.append((name, data))
version = '.'.join(json.loads((ROOT / 'frontend/package.json').read_text())['version'].split('.')[:2])
output = ROOT / f'downloads/roost-{version}.zip'
output.parent.mkdir(exist_ok=True)
with ZipFile(output, 'w', ZIP_DEFLATED) as archive:
    for name, data in entries:
        info = ZipInfo('roost/' + name, date_time=(2026, 11, 17, 21, 0, 0))
        info.compress_type = ZIP_DEFLATED
        mode = 0o100755 if name.endswith('.sh') or name.endswith('/gradlew') else 0o100644
        info.external_attr = mode << 16
        archive.writestr(info, data)
with ZipFile(output) as archive:
    assert archive.testzip() is None
    assert 'roost/frontend/public/android/roost-beta.apk' in archive.namelist()
    assert not any('/.gradle/' in name or '/app/build/' in name or name.endswith(('.keystore', '.jks')) for name in archive.namelist())
(ROOT / 'downloads/SHA256SUMS.txt').write_text(hashlib.sha256(output.read_bytes()).hexdigest() + f'  {output.name}\n')
print(f'{output.name}: {len(entries)} files, {output.stat().st_size} bytes, integrity OK')
