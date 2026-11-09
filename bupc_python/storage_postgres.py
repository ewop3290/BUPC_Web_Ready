"""Shared PostgreSQL storage. Uses the same small key/value model as SQLite."""
from contextlib import contextmanager
from copy import deepcopy
from functools import lru_cache
import json
import os
from psycopg import Error as DatabaseError
from psycopg_pool import ConnectionPool, PoolTimeout
from engine import DEFAULTS, new_tournament, clock_command


@lru_cache(maxsize=1)
def pool():
    # The connection string stays on the server, in Streamlit Secrets.
    return ConnectionPool(os.environ['BUPC_DATABASE_URL'], min_size=1, max_size=4,
                          timeout=15, kwargs={'connect_timeout': 10,
                          'prepare_threshold': None, 'sslmode': 'require'})


@contextmanager
def connection(write=False):
    try:
        with pool().connection() as db:
            with db.transaction():
                if write:
                    # One transaction at a time prevents simultaneous sign-ins losing data.
                    db.execute('SELECT pg_advisory_xact_lock(73190241)')
                yield db
    except (DatabaseError, PoolTimeout):
        raise ValueError('Database unavailable. Check the connection before trying again.') from None


def read(key, default=None):
    with connection() as db:
        row = db.execute('SELECT value FROM bupc_private.kv WHERE key=%s', (key,)).fetchone()
    return json.loads(row[0]) if row else deepcopy(default)


def put(db, key, value):
    db.execute('INSERT INTO bupc_private.kv (key, value) VALUES (%s, %s) '
               'ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value',
               (key, json.dumps(value)))


def defaults():
    return read('defaults', DEFAULTS)


def current():
    return read('current')


def eboard_roster():
    """Saved E-Board names, shared by every tournament."""
    return read('eboard_roster', [])


def save_eboard_roster(names):
    with connection(write=True) as db:
        put(db, 'eboard_roster', list(names))


def create(name, config):
    tournament = new_tournament(name, config)
    with connection(write=True) as db:
        row = db.execute("SELECT value FROM bupc_private.kv WHERE key='current'").fetchone()
        if row:
            old = json.loads(row[0])
            clock_command(old, 'pause')
            put(db, 'archive:'+old['id'], old)
        put(db, 'defaults', config)
        put(db, 'current', tournament)


def mutate(tid, operation, revision=None):
    with connection(write=True) as db:
        row = db.execute("SELECT value FROM bupc_private.kv WHERE key='current'").fetchone()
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
        return [json.loads(row[0]) for row in db.execute(
            "SELECT value FROM bupc_private.kv WHERE key LIKE 'archive:%'")]


def resume(tid):
    with connection(write=True) as db:
        row = db.execute('SELECT value FROM bupc_private.kv WHERE key=%s', ('archive:'+tid,)).fetchone()
        if not row:
            raise ValueError('Saved tournament not found.')
        restored = json.loads(row[0])
        current_row = db.execute("SELECT value FROM bupc_private.kv WHERE key='current'").fetchone()
        if current_row:
            old = json.loads(current_row[0])
            clock_command(old, 'pause')
            put(db, 'archive:'+old['id'], old)
        clock_command(restored, 'pause')
        restored['revision'] += 1
        put(db, 'current', restored)


def import_local_records(records):
    """Copy existing SQLite records only into an empty cloud database."""
    with connection(write=True) as db:
        if db.execute('SELECT 1 FROM bupc_private.kv LIMIT 1').fetchone():
            raise ValueError('Cloud database is not empty. No records were changed.')
        for key, value in records:
            data = json.loads(value)
            if key == 'current' or key.startswith('archive:'):
                clock_command(data, 'pause')
            put(db, key, data)
