"""
Creates the schema, master data and reporting views (runs sql/01..03 in order).
Works without psql on the PATH. The database and user must exist first, e.g. as the postgres superuser:

    CREATE USER mis_user WITH PASSWORD 'mis_pass';
    CREATE DATABASE project_mis OWNER mis_user;

Usage:
    python scripts/setup_database.py
"""
import sys
from pathlib import Path

import psycopg2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from etl.config import DATABASE_URL  # noqa: E402

if __name__ == "__main__":
    with psycopg2.connect(DATABASE_URL) as conn, conn.cursor() as cur:
        for f in sorted((ROOT / "sql").glob("0*.sql")):
            cur.execute(f.read_text(encoding="utf-8"))
            print(f"ran {f.name}")
    print("database ready")
