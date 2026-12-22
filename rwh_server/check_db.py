"""Check a Postgres (Supabase) database for the web system, and create its tables.

    python -m rwh_server.check_db            # uses DATABASE_URL from the environment, else from .env

Creates the tables if missing (with Row Level Security on), then does a write-read-delete round trip inside a
transaction that is rolled back. Prints table names and counts only: never the URL, password or any row data."""
from __future__ import annotations

import os
import sys
import time

from experiments import ROOT

from . import db


def main() -> int:
    if not os.environ.get("DATABASE_URL"):
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env", override=False)
    url = os.environ.get("DATABASE_URL", "")
    if not db.is_postgres(url):
        print("DATABASE_URL is not set to a postgres:// or postgresql:// URL (environment or .env).")
        return 2
    t0 = time.time()
    try:
        db.init(url)
        con = db.connect(url)
    except Exception as ex:                                   # noqa: BLE001
        msg = str(ex).replace(url, "<DATABASE_URL>")
        print(f"Could not connect or create tables: {type(ex).__name__}: {msg[:300]}")
        return 1
    try:
        tables = [r[0] for r in con.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename").fetchall()]
        rls = {r[0]: r[1] for r in con.execute(
            "SELECT relname, relrowsecurity FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'")}
        cur = con.execute("INSERT INTO audit (user_id, action, detail, ip, at) VALUES (?, ?, ?, ?, ?)",
                          (None, "check_db", "round trip", "check", db.now()))
        back = con.execute("SELECT action FROM audit WHERE id = ?", (cur.lastrowid,)).fetchone()
        con.rollback()                                        # leave nothing behind
        print(f"Connected in {time.time() - t0:.1f} s.")
        for t in tables:
            n = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            print(f"  {t:<15} {n:>6} rows   row level security: {'on' if rls.get(t) else 'OFF'}")
        ok = back is not None and back["action"] == "check_db" and all(rls.get(t) for t in tables)
        print("Round trip (insert, read, roll back): " + ("ok" if back is not None else "FAILED"))
        print("All good." if ok else "Something is wrong: see above.")
        return 0 if ok else 1
    finally:
        con.close()


if __name__ == "__main__":
    sys.exit(main())
