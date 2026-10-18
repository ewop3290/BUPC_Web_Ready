-- Run once in the Supabase SQL Editor before opening the app.
-- Keep this schema out of the Supabase Data API's exposed schemas.
CREATE SCHEMA IF NOT EXISTS bupc_private;
REVOKE ALL ON SCHEMA bupc_private FROM PUBLIC;
CREATE TABLE IF NOT EXISTS bupc_private.kv (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
REVOKE ALL ON TABLE bupc_private.kv FROM PUBLIC;
ALTER TABLE bupc_private.kv ENABLE ROW LEVEL SECURITY;
-- The server connects using the postgres database role via Session pooler.
-- Never put this database password in browser code or a public GitHub file.
