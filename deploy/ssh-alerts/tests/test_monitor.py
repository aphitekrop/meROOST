import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

spec = importlib.util.spec_from_file_location('monitor', Path(__file__).resolve().parents[1] / 'monitor.py')
monitor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor)
OWN = 'SHA256:' + 'a' * 43
OTHER = 'SHA256:' + 'b' * 43
CONFIG = {'trusted_keys': [{'user': 'root', 'fingerprint': OWN}]}


def entry(message, identity='cursor-1'):
    return {'MESSAGE': message, '__CURSOR': identity, '__REALTIME_TIMESTAMP': '1700000000000000'}


def login(ip='203.0.113.1', user='root', key=OWN):
    return f'Accepted publickey for {user} from {ip} port 2222 ssh2: ED25519 {key}'


class MonitorTests(unittest.TestCase):
    def test_trusted_key_survives_vpn_changes(self):
        for ip in ('203.0.113.1', '198.51.100.2', '2001:db8::1'):
            self.assertIsNone(monitor.alert(entry(login(ip=ip)), CONFIG))

    def test_other_key_password_and_other_account_alert(self):
        for message in (login(key=OTHER), login(user='other'),
                        'Accepted password for root from 203.0.113.2 port 22 ssh2',
                        'Accepted keyboard-interactive/pam for root from 203.0.113.2 port 22 ssh2'):
            self.assertIn('Успешный SSH-вход', monitor.alert(entry(message), CONFIG))
        self.assertIsNotNone(monitor.alert(entry('Accepted unknown format'), CONFIG))
        self.assertIsNone(monitor.alert(entry('Failed password for root from 203.0.113.1'), CONFIG))

    def test_cursor_queue_and_retry_are_durable_and_deduplicate(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'state.sqlite3'
            with monitor.open_state(path) as db:
                event = entry(login(key=OTHER))
                monitor.ingest(db, [event, event], CONFIG)
                self.assertEqual(monitor.get(db, 'cursor'), 'cursor-1')
                with patch.object(monitor, 'send', side_effect=monitor.SafeError('offline')):
                    with self.assertRaises(monitor.SafeError): monitor.flush(db, CONFIG)
            with monitor.open_state(path) as db:
                self.assertEqual(db.execute('select count(*) from outbox where sent is null').fetchone()[0], 1)
                with patch.object(monitor, 'send') as sent:
                    monitor.flush(db, CONFIG)
                    self.assertEqual(sent.call_count, 1)
                self.assertEqual(db.execute('select count(*) from outbox where sent is null').fetchone()[0], 0)

    def test_http_error_does_not_disclose_secret_url(self):
        token = 'example-secret-must-not-appear'
        config = {'token': token}
        error = urllib.error.HTTPError('https://api.telegram.org/bot' + token, 401, 'Unauthorized', {}, None)
        with patch.object(monitor.urllib.request, 'urlopen', side_effect=error):
            with self.assertRaises(monitor.SafeError) as caught: monitor.telegram(config, 'getMe')
        self.assertNotIn(token, str(caught.exception))


if __name__ == '__main__':
    unittest.main()
