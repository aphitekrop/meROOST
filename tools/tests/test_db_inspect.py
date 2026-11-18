import importlib.util
from pathlib import Path
import sqlite3
import tempfile
import unittest
from zipfile import ZipFile
spec = importlib.util.spec_from_file_location('inspect_db', Path(__file__).resolve().parents[1] / 'roost_db_inspect.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class InspectTests(unittest.TestCase):
    def test_report_counts_but_not_content_and_uses_separate_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); original = root / 'original.db'
            with sqlite3.connect(original) as db:
                db.executescript("CREATE TABLE users (created_at TEXT); INSERT INTO users VALUES ('2026-11-17 10:00:00'); CREATE TABLE messages (text TEXT, created_at TEXT); INSERT INTO messages VALUES ('private-marker-never-print', '2026-11-18 10:00:00');")
            before = original.read_bytes()
            archive = root / 'backend.zip'
            with ZipFile(archive, 'w') as z:
                z.write(original, '../../backend/dev.db')
                z.writestr('../../backend/.env', 'DATA_KEYS=private-key-never-print')
            output = root / 'output'; output.mkdir()
            lines, _ = m.inspect_archive(archive, output)
            report = '\n'.join(lines)
            self.assertIn('Целостность: OK', report)
            self.assertIn('Аккаунтов: 1', report)
            self.assertNotIn('private-marker', report)
            self.assertNotIn('private-key', report)
            self.assertEqual(before, original.read_bytes())
            self.assertTrue((output / 'candidate-001/dev.db').exists())
            self.assertFalse((output / 'candidate-001/.env').exists())
            self.assertEqual(m.inspect_database(output / 'candidate-001/ready/recovery-ready.sqlite3')['users'], 1)

    def test_snapshot_includes_committed_wal_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); original = root / 'wal.db'
            with sqlite3.connect(original) as db:
                db.execute('PRAGMA journal_mode=WAL')
                db.execute('CREATE TABLE users (created_at TEXT)')
                db.commit()
                db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
                db.execute("INSERT INTO users VALUES ('2026-11-18 12:00:00')")
                db.commit()
                archive = root / 'backend.zip'
                with ZipFile(archive, 'w') as z:
                    for suffix in ('', '-wal', '-shm'):
                        path = Path(str(original) + suffix)
                        if path.exists(): z.write(path, 'backend/dev.db' + suffix)
                output = root / 'out'; output.mkdir()
                m.inspect_archive(archive, output)
                ready = output / 'candidate-001/ready/recovery-ready.sqlite3'
                self.assertEqual(m.inspect_database(ready)['users'], 1)
                self.assertFalse(Path(str(ready) + '-wal').exists())

    def test_invalid_database_is_not_treated_as_recoverable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); archive = root / 'backend.zip'; output = root / 'out';output.mkdir()
            with ZipFile(archive, 'w') as z:z.writestr('backend/dev.db', 'not-a-sqlite-file')
            lines, _ = m.inspect_archive(archive, output)
            self.assertIn('Заголовок SQLite: НЕТ', '\n'.join(lines))
            self.assertEqual(list(output.iterdir()), [])

if __name__ == '__main__': unittest.main()
