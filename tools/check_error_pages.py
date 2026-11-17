"""Isolated real-Caddy checks. Usage: python tools/check_error_pages.py /path/to/caddy"""
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
state = {'status': 200, 'credentials': False}

class Backend(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/health':
            state['credentials'] = bool(self.headers.get('Authorization') or self.headers.get('Cookie'))
            self.send_response(state['status'])
        else:
            self.send_response(403)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(b'{"detail":"test backend"}')

    def log_message(self, *_):
        pass


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def main():
    binary = str(Path(sys.argv[1]).resolve())
    backend = ThreadingHTTPServer(('127.0.0.1', 0), Backend)
    threading.Thread(target=backend.serve_forever, daemon=True).start()
    port = free_port()
    config = (ROOT / 'deploy/Caddyfile').read_text()
    config = config.replace('{SITE}', f'http://127.0.0.1:{port}')
    config = config.replace('/opt/socnet/app', str(ROOT))
    config = config.replace('127.0.0.1:8000', f'127.0.0.1:{backend.server_port}')
    with tempfile.TemporaryDirectory() as folder:
        config_path = Path(folder) / 'Caddyfile'
        config_path.write_text('{\n admin off\n auto_https off\n}\n' + config)
        proc = subprocess.Popen([binary, 'run', '--config', str(config_path), '--adapter', 'caddyfile'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        def request(path, accept='text/html', method='GET'):
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
            conn.request(method, path, headers={'Accept': accept, 'Authorization': 'Bearer test', 'Cookie': 'test=1'})
            res = conn.getresponse()
            result = res.status, dict(res.getheaders()), res.read()
            conn.close()
            return result
        try:
            for _ in range(100):
                try:
                    request('/errors/preview.html')
                    break
                except OSError:
                    time.sleep(.05)
            status, headers, body = request('/settings/data?example=1')
            assert 'must-revalidate' in headers['Cache-Control']
            assert status == 200 and b'<div id="root"' in body, (status, body[:300])
            assert not state['credentials'], 'health must not forward credentials'
            status, _, body = request('/api/private', 'application/json')
            assert status == 403 and b'test backend' in body
            for code in (500, 502, 503, 504, 507):
                state['status'] = code
                status, headers, body = request('/login?keep=url')
                assert status == code and f'HTTP {code}'.encode() in body, (code, status, body[:100])
                assert headers['Cache-Control'] == 'no-store'
            backend.shutdown()
            backend.server_close()
            status, _, body = request('/settings/data')
            assert status == 502 and 'Связь прервалась'.encode() in body
            status, headers, body = request('/api/health', 'application/json')
            assert status == 502 and headers['Content-Type'] == 'application/json' and b'"detail"' in body
            status, _, body = request('/login', method='HEAD')
            assert status == 502 and body == b''
            status, headers, body = request('/errors/preview.html')
            assert headers['X-Frame-Options'] == 'SAMEORIGIN'
            assert status == 200 and b'<title>' in body, (status, body[:100])
            status, headers, body = request('/android/roost-beta.apk')
            assert status == 200 and body == (ROOT / 'frontend/public/android/roost-beta.apk').read_bytes()
            assert headers['Content-Type'] == 'application/vnd.android.package-archive'
            assert 'Roost.beta.apk' in headers['Content-Disposition']
            status, _, body = request('/android/missing.apk', 'application/json')
            assert status == 404 and b'<div id="root"' not in body
            status, headers, body = request('/android/update.json', 'application/json')
            import json
            update = json.loads(body)
            assert status == 200 and update['schema'] == 1 and update['webBuild']
            assert update['android']['versionCode'] == json.loads((ROOT / 'frontend/public/android/apk.json').read_text())['versionCode']
            assert headers['Cache-Control'] == 'no-store'
            status, _, body = request('/errors/404.html')
            assert status == 200 and b'HTTP 404' in body
            print('PASS: healthy SPA, API JSON, credentials, 5 server statuses, backend offline, HEAD, independent previews, offline APK download')
        finally:
            proc.terminate()
            proc.wait(timeout=10)
            backend.server_close()

if __name__ == '__main__':
    main()
