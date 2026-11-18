#!/usr/bin/env python3
"""Inspect SQLite backups inside ZIP files. Never replaces the current database or .env."""
import argparse
from contextlib import closing
import datetime as dt
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import sys
import uuid
from zipfile import ZipFile, BadZipFile

MAX_COMPONENT = 512 * 1024 * 1024
MAGIC = b'SQLite format 3\x00'


def choose_archives():
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox
        root = tk.Tk()
        root.withdraw()
        try:
            selected = []
            while True:
                files = filedialog.askopenfilenames(title='Выберите backend.zip', filetypes=[('ZIP archives', '*.zip')])
                selected.extend(Path(p) for p in files if Path(p) not in selected)
                if not files or not messagebox.askyesno('Архивы Roost', 'Добавить ещё один ZIP из другой папки?'):
                    break
        finally:
            root.destroy()
        return selected
    except Exception:
        if not sys.stdin.isatty():
            raise RuntimeError('Передайте пути ZIP-файлов аргументами.') from None
        paths = []
        while True:
            value = input('Полный путь к ZIP (Enter — закончить): ').strip().strip('"')
            if not value:
                return paths
            paths.append(Path(value))


def date_value(value):
    if not isinstance(value, str):
        return '-'
    try:
        return dt.datetime.fromisoformat(value).isoformat(sep=' ')
    except ValueError:
        return 'не удалось определить дату'


def inspect_database(path):
    result = {'integrity': 'не пройдена', 'users': '-', 'posts': '-', 'messages': '-', 'latest': '-'}
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
            db.execute('PRAGMA trusted_schema=OFF')
            db.execute('PRAGMA query_only=ON')
            checks = db.execute('PRAGMA quick_check').fetchall()
            if checks != [('ok',)]:
                return result
            result['integrity'] = 'OK'
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            latest = []
            for table in ('users', 'posts', 'messages'):
                if table not in tables:
                    continue
                result[table] = db.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                columns = {r[1] for r in db.execute(f'PRAGMA table_info("{table}")')}
                if 'created_at' in columns:
                    value = db.execute(f'SELECT MAX(created_at) FROM "{table}"').fetchone()[0]
                    if value:
                        latest.append(date_value(value))
            result['latest'] = max(latest) if latest else '-'
    except sqlite3.Error:
        pass
    return result


def inspect_archive(archive, output, start=1):
    lines = ['\nАРХИВ: ' + str(archive.resolve())]
    index = start
    with ZipFile(archive) as z:
        members = z.infolist()
        names = {m.filename for m in members}
        candidates = [m for m in members if m.filename.lower().endswith(('.db', '.sqlite', '.sqlite3', '.db.bak'))]
        if not candidates:
            lines.append('Файлы баз данных не найдены.')
        for info in candidates:
            identity = f'candidate-{index:03d}'
            index += 1
            lines.extend(['\n' + identity, 'Файл внутри архива: ' + info.filename, 'Размер: ' + str(info.file_size),
                'Дата файла в ZIP (без часового пояса): ' + dt.datetime(*info.date_time).isoformat(sep=' ')])
            if info.file_size > MAX_COMPONENT:
                lines.append('Слишком большой файл; не извлечён.')
                continue
            with z.open(info) as source:
                header = source.read(16)
            if header != MAGIC:
                lines.append('Заголовок SQLite: НЕТ. Файл не изменён, содержимое не выводится.')
                continue
            components = [info]
            for suffix in ('-wal', '-shm'):
                name = info.filename + suffix
                if name in names:
                    component = z.getinfo(name)
                    if component.file_size > MAX_COMPONENT:
                        lines.append('Слишком большой сопутствующий файл; проверка пропущена.')
                        components = []
                        break
                    components.append(component)
            if not components:
                continue
            folder = output / identity
            folder.mkdir(mode=0o700)
            basename = re.sub(r'[^A-Za-z0-9._-]', '_', PurePosixPath(info.filename.replace('\\', '/')).name)
            for component in components:
                suffix = component.filename[len(info.filename):]
                with z.open(component) as source, (folder / (basename + suffix)).open('xb') as target:
                    shutil.copyfileobj(source, target)
            path = folder / basename
            result = inspect_database(path)
            ready = None
            if result['integrity'] == 'OK':
                # SQLite backup includes committed WAL pages in a separate standalone copy.
                ready_folder = folder / 'ready'
                ready_folder.mkdir(mode=0o700)
                ready = ready_folder / 'recovery-ready.sqlite3'
                with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as source:
                    with closing(sqlite3.connect(ready)) as target:
                        source.backup(target)
                        target.execute('PRAGMA journal_mode=DELETE')
                if inspect_database(ready)['integrity'] != 'OK':
                    ready = None
            prefix = info.filename.rsplit('/', 1)[0] + '/' if '/' in info.filename else ''
            lines.extend(['Заголовок SQLite: ДА', 'Целостность: ' + result['integrity'],
                'Аккаунтов: ' + str(result['users']), 'Постов: ' + str(result['posts']),
                'Сообщений: ' + str(result['messages']), 'Последняя дата записей: ' + result['latest'],
                '.env рядом в архиве: ' + ('ДА' if prefix + '.env' in names else 'НЕТ'),
                'Отдельная копия для проверки: ' + str(path),
                'Готовая копия без WAL: ' + (str(ready) if ready else 'не создана')])
    return lines, index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', nargs='*', type=Path)
    args = parser.parse_args()
    archives = args.archives or choose_archives()
    if not archives:
        print('Ничего не выбрано. Файлы не изменены.')
        return
    output = Path.home() / ('Roost-db-inspection-' + uuid.uuid4().hex[:10])
    output.mkdir(mode=0o700)
    lines = ['ПРОВЕРКА КОПИЙ ROOST', 'Текущая dev.db и .env НЕ изменяются.',
             'Тексты сообщений, имена пользователей и секреты НЕ выводятся.']
    index = 1
    for archive in archives:
        try:
            report, index = inspect_archive(archive, output, index)
            lines.extend(report)
        except (OSError, BadZipFile, RuntimeError):
            lines.append('Не удалось проверить ZIP: ' + str(archive))
    lines.extend(['\nВосстановление не выполнялось. Пока не копируйте файлы поверх dev.db.',
                  'Отчёт: ' + str(output / 'report.txt')])
    report = '\n'.join(lines)
    (output / 'report.txt').write_text(report, encoding='utf-8')
    print(report)


if __name__ == '__main__':
    main()
