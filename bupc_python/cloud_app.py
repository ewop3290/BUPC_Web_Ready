"""Streamlit Cloud entrypoint with shared storage and one E-Board password."""
import os
from pathlib import Path
import runpy
import sys
import streamlit as st

# Streamlit runs from the repository root even if this file is in a subfolder.
root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))
for key in ('BUPC_DATABASE_URL', 'BUPC_ACCESS_PASSWORD'):
    value = os.environ.get(key)
    if not value:
        try:
            value = st.secrets.get(key)
        except FileNotFoundError:
            value = None
    if not value or 'CHANGE_ME' in str(value):
        st.error('Deployment setup is incomplete. Add '+key+' in the app Secrets settings.')
        st.stop()
    os.environ[key] = str(value)

# Optional: follow knockouts recorded on the points website.
for key in ('POINTS_FIREBASE_PROJECT_ID', 'POINTS_FIREBASE_API_KEY'):
    if not os.environ.get(key):
        try:
            value = st.secrets.get(key)
        except FileNotFoundError:
            value = None
        if value:
            os.environ[key] = str(value)

# The local version keeps SQLite. This entrypoint always uses PostgreSQL.
import storage_postgres
sys.modules['storage'] = storage_postgres
try:
    storage_postgres.current()
except Exception:
    st.error('Database connection failed. Check the connection string and run database_setup.sql in Supabase.')
    st.stop()
runpy.run_path(str(root / 'app.py'), run_name='__main__')
