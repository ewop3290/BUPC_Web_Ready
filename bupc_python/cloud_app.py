"""Streamlit Cloud entrypoint; requires persistent storage and a private admin secret."""
import os
from pathlib import Path
import runpy
import sys
import streamlit as st

# Streamlit runs from the repository root even if this file is in a subfolder.
root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))
for key in ('BUPC_DATABASE_URL', 'BUPC_ADMIN_PASSWORD', 'BUPC_ACCESS_PASSWORD'):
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

if os.environ['BUPC_ADMIN_PASSWORD'] == 'bupc':
    st.error('Set a new BUPC_ADMIN_PASSWORD in Secrets before using the online app.')
    st.stop()

# The local version keeps SQLite. This entrypoint always uses PostgreSQL.
import storage_postgres
sys.modules['storage'] = storage_postgres
try:
    storage_postgres.current()
except Exception:
    st.error('Database connection failed. Check the connection string and run database_setup.sql in Supabase.')
    st.stop()
runpy.run_path(str(root / 'app.py'), run_name='__main__')
