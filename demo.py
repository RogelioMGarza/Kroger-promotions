"""Live demo helper: runs demo_commit_and_reset.sql against the dashboard's database.

    python demo.py add      PART 1: add 10 units to the demo row and commit (then press Refresh)
    python demo.py reset    PART 2: put the original values back (then press Refresh)
    python demo.py check    CHECK:  totals (expect 524950 | 10293354 | 27927722.58)
    python demo.py reload   bundled database only: reload all data from data/supermarket.sql.gz

Uses the same settings as the dashboard: your PostgreSQL if PGDATABASE is set, else the
built-in database. The statements are taken from demo_commit_and_reset.sql unchanged.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import dashboard_core as core

SQL_FILE = Path(__file__).resolve().parent / "demo_commit_and_reset.sql"
PARTS = {"add": "PART 1", "reset": "PART 2", "check": "CHECK"}


def statement(part: str) -> str:
    text = SQL_FILE.read_text(encoding="utf-8")
    sections = re.split(r"^-- (PART 1|PART 2|CHECK)\.", text, flags=re.MULTILINE)
    body = dict(zip(sections[1::2], sections[2::2]))[part]
    body = body.split("\n", 1)[1]  # drop the rest of the "-- PART n. ..." comment line
    code = "\n".join(line for line in body.splitlines() if not line.lstrip().startswith("--"))
    return code.strip().rstrip(";")


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in (*PARTS, "reload"):
        print(__doc__)
        return 2
    action = sys.argv[1]
    settings = core.connection_settings()
    if action == "reload":
        if settings["MODE"] != "bundled":
            print("reload only applies to the built-in database.")
            return 1
        core.load_bundled_data(settings["CONNINFO"], replace=True)
        print("Built-in database reloaded from data/supermarket.sql.gz.")
        return 0
    sql = statement(PARTS[action])
    with core.connect(settings, read_only=(action == "check")) as conn:
        cur = conn.execute(sql)
        cols = [d.name for d in cur.description]
        rows = cur.fetchall()
    print(" | ".join(cols))
    for r in rows:
        print(" | ".join(str(v) for v in r))
    if action == "add" and not rows:
        print("No row changed: the demo row was already changed. Run `python demo.py reset` first.")
    elif action in ("add", "reset"):
        print("Committed. Press 'Refresh data' in the dashboard.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
