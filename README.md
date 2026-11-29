# BUPC Tournament Kiosk

A web app that runs live poker tournaments for the **Binghamton University Poker Club (BUPC)**. It handles player check-in, the blind-level clock, random seating and the final player log, and it replaces the Google Sheets and third-party clock app the club used before.

Built with **Python, Streamlit and Supabase (PostgreSQL)**.

<!-- Screenshots: add images of the Registration, Clock and Seating screens here, e.g.
![Clock screen](docs/clock.png) -->

## Features

- **Registration:** check players in, record re-buys and payments, and see entry counts, fees collected and total chips update automatically.
- **Blind-level clock:** configurable levels with a countdown, automatic level changes and a sound alert, plus a full-screen view for the projector that shows players remaining and the average chip stack.
- **Random seating:** splits players into tables of 7, 8 or 9 so that table sizes differ by at most one player. E-Board members are spread evenly across tables and placed in fixed seats (seat 1, and seat 5 when a table has two).
- **Points-website sync:** reads knockouts recorded on the club's points tracker (Cloud Firestore REST API) and marks those players as eliminated in the kiosk within seconds, so nobody has to enter them twice. The sync is read-only and backs off after errors.
- **Shared access for the E-Board:** every device sees the same live tournament. Admin controls are behind a separate password, and simultaneous edits from two windows are detected so one doesn't silently overwrite the other.
- **Tournament archive:** past tournaments are saved and can be reopened.

## How it's built

| File | Role |
| --- | --- |
| `bupc_python/app.py` | Streamlit screens: Registration, Clock, Seating, Players, Setup |
| `bupc_python/engine.py` | Tournament logic: registration, totals, clock, seating algorithm |
| `bupc_python/points_sync.py` | Reads knockouts from the points website |
| `bupc_python/storage_postgres.py` | Supabase/PostgreSQL storage for the online version, with revision checks |
| `bupc_python/storage.py` | SQLite storage for running locally on one PC |
| `bupc_python/display.py` | Projector clock and seating display |
| `bupc_python/tests/` | Unit tests for the engine, seating, sync and app flows |

Secrets (database URL and passwords) are read from environment variables or Streamlit Secrets and are never stored in the code. See `bupc_python/.streamlit/secrets.example.toml`.

## Running it

**Locally (SQLite):**

```bash
cd bupc_python
pip install -r requirements.txt
echo 'BUPC_ADMIN_PASSWORD = "choose-a-password"' > .streamlit/secrets.toml
python run.py
```

There is no default admin password; admin controls stay locked until one is set.

**Online (Streamlit Community Cloud + Supabase):** create the tables with `bupc_python/database_setup.sql`, add the values from `secrets.example.toml` to Streamlit Secrets, and deploy `bupc_python/cloud_app.py`. Step-by-step setup instructions (in Korean) are in [`bupc_python/README.md`](bupc_python/README.md).

**Tests:**

```bash
cd bupc_python
python -m pytest tests
```

## Author

Jin Noh, Binghamton University, B.S. Computer Science
