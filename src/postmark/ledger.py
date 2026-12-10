from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from .rules import BenchFault

SCHEMA = '''
CREATE TABLE IF NOT EXISTS press_archive (
    revision INTEGER PRIMARY KEY,
    previous TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    snapshot BLOB NOT NULL
);
'''


def canonical(state):
    return json.dumps(state, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode('ascii')


def digest(previous, payload):
    return sha256(previous.encode('ascii') + b'\n' + payload).hexdigest()


class Ledger:
    def __init__(self, target):
        self.file = Path(target)
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with self.session() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript(SCHEMA)

    @contextmanager
    def session(self, change=False):
        connection = sqlite3.connect(self.file, isolation_level=None)
        try:
            if change:
                connection.execute('BEGIN IMMEDIATE')
            yield connection
            if change:
                connection.commit()
        except BaseException:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def access(self, action, args=(), change=False):
        with self.session(change) as db:
            tail = db.execute('SELECT revision, previous, fingerprint, snapshot FROM press_archive ORDER BY revision DESC LIMIT 1').fetchone()
            if tail is None:
                revision, signature, previous, state = 0, 'start', b'{}', {}
            else:
                revision, ancestor, signature, previous = tail
                if digest(ancestor, previous) != signature:
                    raise BenchFault('current press ledger snapshot failed its integrity check', 409)
                state = json.loads(previous)
            result = action(state, *args)
            if change:
                encoded = canonical(state)
                if encoded != previous:
                    db.execute('INSERT INTO press_archive VALUES (?, ?, ?, ?)',
                               (revision + 1, signature, digest(signature, encoded), encoded))
            return result

    def history(self):
        with self.session() as db:
            rows = db.execute('SELECT revision, previous, fingerprint, snapshot FROM press_archive ORDER BY revision').fetchall()
        link = 'start'
        for index, (revision, ancestor, signature, body) in enumerate(rows, 1):
            if revision != index or ancestor != link or digest(ancestor, body) != signature:
                raise BenchFault(f'ledger history breaks at revision {revision}', 409)
            link = signature
        return rows

    def audit(self):
        events = self.history()
        snapshots = [{'revision': revision, 'bytes': len(body), 'digest': signature}
                     for revision, _, signature, body in events]
        return {'head': events[-1][2] if events else 'start', 'snapshots': snapshots}

    def stages(self):
        counts = []
        prior = None
        for revision, _, _, body in self.history():
            state = json.loads(body)
            now = {name: len(state.get(name, {})) for name in
                   ('editions', 'cardstock', 'jobs', 'pulls', 'inspections', 'receipts')}
            changed = {name: size for name, size in now.items() if prior is None or size != prior[name]}
            counts.append({'revision': revision, 'register_counts': now, 'count_changes': changed})
            prior = now
        return counts
