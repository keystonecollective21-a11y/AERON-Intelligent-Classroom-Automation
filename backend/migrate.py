"""Apply SQL files in migrations/ once each. Usage: python migrate.py"""
import os
import pathlib
import sys

import psycopg
from dotenv import load_dotenv

load_dotenv()
url = os.getenv("DATABASE_URL")
if not url:
    sys.exit("DATABASE_URL is not set")

with psycopg.connect(url) as conn:
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
    done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}
    for f in sorted(pathlib.Path(__file__).parent.joinpath("migrations").glob("*.sql")):
        if f.name in done:
            print(f"skip    {f.name}")
            continue
        with conn.transaction():
            conn.execute(f.read_text())
            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (f.name,))
        print(f"applied {f.name}")
print("done")
