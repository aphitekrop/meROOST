#!/usr/bin/env python3
"""Read-only SSH login alerts. No SSH/PAM configuration changes. Python stdlib only."""
import argparse
import datetime as dt
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

CONFIG = Path('/etc/roost-ssh-alerts/config.json')
STATE = Path('/var/lib/roost-ssh-alerts/state.sqlite3')
ACCEPTED = re.compile(r'^Accepted (\S+) for (\S+) from (\S+) port (\d+)')
FINGERPRINT = re.compile(r'\bSHA256:[A-Za-z0-9+/]+={0,2}(?=\s|$)')


class SafeError(Exception):
    pass


def telegram(config, method, values=None):
    # Never print the URL: it contains the bot token.
    data = urllib.parse.urlencode(values or {}).encode()
    request = urllib.request.Request('https://api.telegram.org/bot' + config['token'] + '/' + method, data=data)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            result = json.loads(response.read(65536))
        if not result.get('ok'):
            raise SafeError('Telegram отклонил запрос; проверьте бота и chat ID.')
        return result['result']
    except urllib.error.HTTPError as error:
        raise SafeError(f'Telegram: HTTP {error.code}. Проверьте токен, chat ID и нажмите /start у бота.') from None
    except (OSError, ValueError):
        raise SafeError('Telegram недоступен или ответ некорректен. Токен в журнал не записан.') from None


def send(config, message):
    telegram(config, 'sendMessage', {'chat_id': config['chat_id'], 'text': message[:3800], 'disable_web_page_preview': 'true'})


def open_state(path=STATE):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(path)
    db.executescript('''CREATE TABLE IF NOT EXISTS state (name TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS outbox (id TEXT PRIMARY KEY, message TEXT NOT NULL, created REAL NOT NULL, sent REAL);''')
    return db


def get(db, name, default=''):
    row = db.execute('SELECT value FROM state WHERE name=?', (name,)).fetchone()
    return row[0] if row else default


def put(db, name, value):
    db.execute('INSERT OR REPLACE INTO state VALUES (?, ?)', (name, str(value)))


def queue(db, identity, message):
    db.execute('INSERT OR IGNORE INTO outbox VALUES (?, ?, ?, NULL)', (identity, message, time.time()))


def alert(entry, config):
    message = entry.get('MESSAGE', '')
    if not isinstance(message, str) or not message.startswith('Accepted '):
        return None
    match = ACCEPTED.match(message)
    if not match:
        return 'SSH: нераспознанная успешная аутентификация\n' + message[:1500]
    method, user, address, port = match.groups()
    fingerprint = FINGERPRINT.search(message)
    fingerprint = fingerprint.group(0) if fingerprint else ''
    trusted = config.get('trusted_keys', [])
    if method == 'publickey' and any(k['user'] == user and k['fingerprint'] == fingerprint for k in trusted):
        return None
    stamp = int(entry.get('__REALTIME_TIMESTAMP', 0)) / 1_000_000
    date = dt.datetime.fromtimestamp(stamp, dt.timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')
    return (f'⚠️ Успешный SSH-вход на {socket.gethostname()}\nВремя: {date}\n'
            f'Пользователь: {user}\nIP: {address}\nПорт клиента: {port}\nСпособ: {method}\n'
            f'Ключ: {fingerprint or "нет отпечатка"}\nВход не совпал с доверенным ключом этого пользователя.')


def ingest(db, entries, config):
    for entry in entries:
        cursor = entry.get('__CURSOR')
        if not cursor:
            raise SafeError('Запись журнала без cursor; позиция не изменена.')
        message = alert(entry, config)
        if message:
            queue(db, cursor, message)
        put(db, 'cursor', cursor)
    # Outbox and cursor are committed together: a failed Telegram request cannot lose an alert.
    db.commit()


def read_journal(arguments):
    command = ['journalctl', '--no-pager', '--output=json', '--unit=ssh.service', '--unit=sshd.service'] + arguments
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=15, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise SafeError('Не удалось прочитать журнал SSH; позиция сохранена.') from None
    if result.returncode:
        return None
    try:
        return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
    except ValueError:
        raise SafeError('Журнал вернул некорректный JSON; позиция сохранена.') from None


def flush(db, config):
    pending = db.execute('SELECT id, message FROM outbox WHERE sent IS NULL ORDER BY created LIMIT 3').fetchall()
    for index, (identity, message) in enumerate(pending):
        if index:
            time.sleep(1.1)  # Avoid bursts against Telegram's per-chat rate limit.
        try:
            send(config, message)
        except SafeError:
            # Keep pending messages for the next timer invocation.
            raise
        db.execute('UPDATE outbox SET sent=? WHERE id=?', (time.time(), identity))
        db.commit()
    db.execute('DELETE FROM outbox WHERE sent IS NOT NULL AND sent < ?', (time.time() - 30 * 86400,))
    db.commit()


def configure(args):
    if CONFIG.exists():
        raise SafeError('Настройка уже существует. Токен сохранён; повторно configure не требуется.')
    if not re.fullmatch(r'SHA256:[A-Za-z0-9+/]{43}=?', args.trusted_key or ''):
        raise SafeError('Укажите полный --trusted-key SHA256:...')
    if not re.fullmatch(r'-?[0-9]+', args.chat_id or ''):
        raise SafeError('Укажите числовой --chat-id.')
    if not sys.stdin.isatty():
        raise SafeError('Настройте токен в интерактивном SSH-терминале, не через pipe.')
    started = time.time()
    token = getpass.getpass('Вставьте токен Telegram-бота (ввод скрыт): ').strip()
    if not re.fullmatch(r'[0-9]+:[A-Za-z0-9_-]{20,}', token):
        raise SafeError('Формат токена неверен.')
    config = {'token': token, 'chat_id': args.chat_id,
              'trusted_keys': [{'user': args.trusted_user, 'fingerprint': args.trusted_key}]}
    bot = telegram(config, 'getMe')
    if args.bot and bot.get('username', '').lower() != args.bot.lstrip('@').lower():
        raise SafeError('Токен принадлежит другому боту. Проверьте имя в BotFather.')
    CONFIG.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor = os.open(CONFIG, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w') as output:
        json.dump(config, output)
    with open_state() as db:
        put(db, 'last_scan', started)
    print('Токен сохранён в закрытом файле. Бот: @' + bot['username'])


def run(config):
    started = time.time()
    with open_state() as db:
        cursor = get(db, 'cursor')
        since = float(get(db, 'last_scan', str(started)))
        entries = read_journal(['--after-cursor=' + cursor] if cursor else ['--since=@' + str(since)])
        if entries is None and cursor:
            entries = read_journal(['--since=@' + str(max(0, since - 60))])
            if entries is not None:
                queue(db, 'gap-' + hashlib.sha256(cursor.encode()).hexdigest(),
                      '⚠️ Монитор SSH: прежняя позиция журнала недоступна. Возможен пропуск событий при ротации журнала; чтение возобновлено по времени.')
        if entries is None:
            raise SafeError('Чтение журнала SSH не удалось; позиция сохранена.')
        ingest(db, entries, config)
        put(db, 'last_scan', started)
        db.commit()
        flush(db, config)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['configure', 'test', 'run'])
    parser.add_argument('--chat-id')
    parser.add_argument('--trusted-key')
    parser.add_argument('--trusted-user', default='root')
    parser.add_argument('--bot')
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SafeError('Запустите через sudo или под root.')
    if args.command == 'configure':
        configure(args)
        return
    if not CONFIG.exists() or CONFIG.stat().st_mode & 0o077:
        raise SafeError('Нужен закрытый config.json с правами 600; выполните configure.')
    config = json.loads(CONFIG.read_text())
    if not isinstance(config, dict) or not isinstance(config.get('token'), str) or not re.fullmatch(r'[0-9]+:[A-Za-z0-9_-]{20,}', config['token']):
        raise SafeError('Формат токена в закрытой конфигурации неверен.')
    if args.command == 'test':
        send(config, '✅ Проверка уведомлений SSH. Бот подключён. Вход доверенным ключом не вызывает оповещение, независимо от VPN.')
        print('Проверочное сообщение отправлено. Проверьте Telegram.')
    else:
        run(config)


if __name__ == '__main__':
    try:
        main()
    except (SafeError, ValueError, KeyError, TypeError, OSError, sqlite3.Error) as error:
        # Never include arbitrary exceptions: an HTTP error can contain the secret URL.
        print(str(error) if isinstance(error, SafeError) else 'Ошибка конфигурации монитора SSH.', file=sys.stderr)
        sys.exit(1)
