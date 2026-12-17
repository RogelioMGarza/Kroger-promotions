"""Database access, query loading and number formatting for the dashboard.

Kept separate from app.py so check_acceptance.py can run the same code path
without Streamlit.
"""
from __future__ import annotations

import gzip
import os
import re
import subprocess
import threading
from decimal import Decimal
from pathlib import Path

import pandas as pd
import psycopg

HERE = Path(__file__).resolve().parent
QUERIES_FILE = HERE / "dashboard_queries.sql"
ENV_FILE = HERE / ".env"

DEFAULTS = {"PGHOST": "localhost", "PGPORT": "5432"}
SETTINGS = ["PGHOST", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD"]


# --------------------------------------------------------------------------- settings
def load_env_file(path: Path = ENV_FILE) -> None:
    """Read KEY=VALUE lines from .env into os.environ (real env vars win)."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key, value)


def connection_settings() -> dict[str, str]:
    """Your own PostgreSQL if PGDATABASE is set (env or .env); otherwise the bundled database."""
    load_env_file()
    if os.environ.get("PGDATABASE"):
        settings = {k: os.environ.get(k, DEFAULTS.get(k, "")) for k in SETTINGS}
        settings["MODE"] = "postgres"
        return settings
    return {"MODE": "bundled", "CONNINFO": bundled_conninfo()}


def describe_settings(settings: dict[str, str]) -> dict[str, str]:
    """Settings safe to show on screen: the password is never included."""
    if settings.get("MODE") == "bundled":
        return {"Database": "bundled (built in)", "Data folder": str(bundled_data_dir()),
                "Data file": str(DUMP_FILE.relative_to(HERE))}
    shown = {k: (v or "(not set)") for k, v in settings.items() if k not in ("PGPASSWORD", "MODE")}
    shown["PGPASSWORD"] = "set" if settings.get("PGPASSWORD") else "(not set)"
    return shown


def connect(settings: dict[str, str], read_only: bool = True) -> psycopg.Connection:
    # autocommit=True: every SELECT runs on its own, nothing is ever held open.
    # default_transaction_read_only: the server itself refuses any write.
    options = "-c default_transaction_read_only=on" if read_only else ""
    if settings.get("MODE") == "bundled":
        return psycopg.connect(settings["CONNINFO"], autocommit=True, connect_timeout=10, options=options)
    return psycopg.connect(
        host=settings["PGHOST"],
        port=settings["PGPORT"],
        dbname=settings["PGDATABASE"],
        user=settings["PGUSER"],
        password=settings["PGPASSWORD"],
        autocommit=True,
        connect_timeout=5,
        options=options,
    )


# --------------------------------------------------------------------------- bundled database
# With no database settings, the dashboard starts its own small PostgreSQL (the pgserver
# package ships the binaries) and loads data/supermarket.sql.gz into it the first time.
# The SQL therefore still runs on real PostgreSQL, unchanged.
DUMP_FILE = HERE / "data" / "supermarket.sql.gz"
_server = None
_lock = threading.Lock()


def bundled_data_dir() -> Path:
    custom = os.environ.get("KROGER_PGDATA")
    return Path(custom) if custom else Path.home() / ".kroger_promotions_dashboard" / "pgdata"


def _psql_path() -> Path:
    import pgserver
    bin_dir = Path(pgserver.__file__).parent / "pginstall" / "bin"
    for name in ("psql.exe", "psql"):
        if (bin_dir / name).exists():
            return bin_dir / name
    raise RuntimeError(f"psql was not found in {bin_dir}; reinstall with: pip install -r requirements.txt")


def load_bundled_data(conninfo: str, replace: bool = False) -> None:
    """Load the data file into the bundled database, in one transaction."""
    with psycopg.connect(conninfo, autocommit=True) as conn:
        if replace:
            conn.execute("DROP SCHEMA IF EXISTS supermarket CASCADE")
        elif conn.execute("SELECT to_regclass('supermarket.weekly_sale')").fetchone()[0]:
            return
    sql = gzip.decompress(DUMP_FILE.read_bytes())
    done = subprocess.run([str(_psql_path()), "-q", "-X", "-1", "-v", "ON_ERROR_STOP=1", "-d", conninfo],
                          input=sql, capture_output=True)
    if done.returncode != 0:
        raise RuntimeError("Loading data/supermarket.sql.gz failed:\n" + done.stderr.decode(errors="replace")[-2000:])


def bundled_conninfo() -> str:
    """Start (or reuse) the bundled server, load the data if needed, return its connection string."""
    global _server
    with _lock:
        if _server is None:
            try:
                import pgserver
            except ImportError as exc:  # pragma: no cover
                raise RuntimeError("The bundled database needs the pgserver package: "
                                   "pip install -r requirements.txt") from exc
            data_dir = bundled_data_dir()
            data_dir.parent.mkdir(parents=True, exist_ok=True)
            _server = pgserver.get_server(str(data_dir), cleanup_mode="stop")
            load_bundled_data(_server.get_uri())
        return _server.get_uri()


# --------------------------------------------------------------------------- queries
NAME_LINE = re.compile(r"^--\s*name:\s*(\S+)\s*$", re.MULTILINE)


def load_queries(path: Path = QUERIES_FILE) -> dict[str, str]:
    """Split dashboard_queries.sql on its '-- name: <panel_id>' lines. SQL is not changed."""
    text = path.read_text(encoding="utf-8")
    parts = NAME_LINE.split(text)
    # parts = [preamble, name1, sql1, name2, sql2, ...]
    return {parts[i]: parts[i + 1].strip() for i in range(1, len(parts), 2)}


SIMULATOR_FILE = HERE / "simulator_queries.sql"


def run_all(settings: dict[str, str],
            files: tuple[Path, ...] = (QUERIES_FILE, SIMULATOR_FILE)) -> dict[str, pd.DataFrame]:
    """Run every named query on one read-only connection. Values are kept exact (Decimal)."""
    results: dict[str, pd.DataFrame] = {}
    queries: dict[str, str] = {}
    for f in files:
        queries.update(load_queries(f))
    with connect(settings) as conn:
        for name, sql in queries.items():
            with conn.cursor() as cur:
                cur.execute(sql)
                cols = [d.name for d in cur.description]
                results[name] = pd.DataFrame(cur.fetchall(), columns=cols)
    return results


def to_float(df: pd.DataFrame) -> pd.DataFrame:
    """Copy with Decimal columns turned into floats, for charting."""
    out = df.copy()
    for col in out.columns:
        if out[col].map(lambda v: isinstance(v, Decimal)).any():
            out[col] = out[col].map(lambda v: float(v) if v is not None else None)
    return out


# --------------------------------------------------------------------------- formatting
MINUS = "−"


def pct(v) -> str:
    """+37.6%  /  −8.4%"""
    if v is None or pd.isna(v):
        return "n/a"
    return f"{float(v):+.1f}%".replace("-", MINUS)


def dollars(v, signed: bool = False, decimals: int = 2) -> str:
    """$27,927,722.58  /  +$12.14"""
    if v is None or pd.isna(v):
        return "n/a"
    v = float(v)
    body = f"${abs(v):,.{decimals}f}"
    if v < 0:
        return MINUS + body
    return ("+" + body) if signed else body


def dollars_short(v) -> str:
    """$27.93M"""
    v = float(v)
    for div, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(v) >= div:
            return f"${v / div:,.2f}{suffix}"
    return dollars(v)


def count(v) -> str:
    return f"{int(v):,}"
