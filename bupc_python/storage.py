"""SQLite persistence with transactions; all browser windows share one database."""
from contextlib import contextmanager
from copy import deepcopy
import json
import os
from pathlib import Path
import sqlite3
from engine import DEFAULTS, new_tournament, clock_command

DB = Path(os.environ.get('BUPC_DB', str(Path(__file__).parent / 'data' / 'kiosk.sqlite3')))

@contextmanager
def connection():
    DB.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB, timeout=15)
    db.execute('CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def read(key, default=None):
    with connection() as db:
        row = db.execute('SELECT value FROM kv WHERE key=?', (key,)).fetchone()
    return json.loads(row[0]) if row else deepcopy(default)


def put(db, key, value):
    db.execute('INSERT OR REPLACE INTO kv VALUES (?, ?)', (key, json.dumps(value)))


def defaults():
    return read('defaults', DEFAULTS)


def current():
    return read('current')


def eboard_roster():
    """Saved E-Board names, shared by every tournament."""
    return read('eboard_roster', [])


def save_eboard_roster(names):
    with connection() as db:
        put(db, 'eboard_roster', list(names))


def create(name, config):
    tournament = new_tournament(name, config)
    with connection() as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute("SELECT value FROM kv WHERE key='current'").fetchone()
        if row:
            old = json.loads(row[0])
            clock_command(old, 'pause')
            put(db, 'archive:'+old['id'], old)
        put(db, 'defaults', config)
        put(db, 'current', tournament)


def mutate(tid, operation, revision=None):
    with connection() as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute("SELECT value FROM kv WHERE key='current'").fetchone()
        t = json.loads(row[0]) if row else None
        if not t or t['id'] != tid:
            raise ValueError('The tournament changed. Refresh this page.')
        if revision is not None and t['revision'] != revision:
            raise ValueError('Another window changed these records. Refresh and try again.')
        operation(t)
        t['revision'] += 1
        put(db, 'current', t)
        return t


def archives():
    with connection() as db:
        return [json.loads(row[0]) for row in db.execute("SELECT value FROM kv WHERE key LIKE 'archive:%'")]


def resume(tid):
    with connection() as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT value FROM kv WHERE key=?', ('archive:'+tid,)).fetchone()
        if not row: raise ValueError('Saved tournament not found.')
        restored = json.loads(row[0])
        current_row = db.execute("SELECT value FROM kv WHERE key='current'").fetchone()
        if current_row:
            old = json.loads(current_row[0])
            put(db, 'archive:'+old['id'], old)
        put(db, 'current', restored)
