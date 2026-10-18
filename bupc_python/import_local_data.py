"""Run once on your computer to copy local records into an empty cloud database."""
import argparse
import os
from pathlib import Path
import sqlite3
import tomllib


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('database', type=Path, help='Path to the old data/kiosk.sqlite3 file')
    args = parser.parse_args()
    if not args.database.is_file():
        raise SystemExit('Local database not found. No changes made.')
    if not os.environ.get('BUPC_DATABASE_URL'):
        secret_file = Path(__file__).parent / '.streamlit' / 'secrets.toml'
        if not secret_file.is_file():
            raise SystemExit('Create .streamlit/secrets.toml with BUPC_DATABASE_URL first.')
        settings = tomllib.loads(secret_file.read_text(encoding='utf-8'))
        os.environ['BUPC_DATABASE_URL'] = settings['BUPC_DATABASE_URL']
    with sqlite3.connect(args.database.resolve().as_uri()+'?mode=ro', uri=True) as db:
        records = db.execute('SELECT key, value FROM kv').fetchall()
    if not records:
        raise SystemExit('The local database has no records.')
    import storage_postgres
    try:
        storage_postgres.import_local_records(records)
    except ValueError as error:
        raise SystemExit(str(error))
    except Exception:
        raise SystemExit('Import failed. Check the connection and database setup; no partial import was saved.')
    finally:
        storage_postgres.pool().close()
    print('Imported', len(records), 'records. Timers are paused. Original local data was not changed.')


if __name__ == '__main__':
    main()
