# Kroger promotions: what to repeat, and what to test

A Streamlit dashboard for the dunnhumby **"Breakfast at the Frat"** data (Kroger promotions on cereal,
frozen pizza, mouthwash and pretzels). It answers three questions for a category manager:
which promotion formats lift sales, whether deeper discounts pay off, and whether the extra units
come from more shoppers or bigger baskets. A "Plan a promotion" section estimates what a promotion
would make.

**The data is included.** You do not need to install PostgreSQL: on first run the dashboard
starts its own small PostgreSQL (from the `pgserver` package) and loads `data/supermarket.sql.gz`.
All numbers come from the SQL in `dashboard_queries.sql`, run unchanged on real PostgreSQL.

## Run it

You need **Python 3.10 or newer** ([python.org](https://www.python.org/downloads/)).

1. Download the repo: **Code → Download ZIP**, then unzip it (or `git clone` it).
2. Start it:
   - **Windows:** double-click `run_dashboard.bat`
   - **macOS / Linux:** run `./run_dashboard.sh` in a terminal

The browser opens at http://localhost:8501. The first run installs the packages and loads the
data, so it takes a few minutes; after that it starts in about 20 seconds.

Prefer doing it by hand?

```
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Check the numbers

```
python check_acceptance.py
```

Runs every query and compares every cell with `expected_results.txt`, plus the acceptance values
in `DASHBOARD_BRIEF.md`. It should end with `ALL CHECKS PASS`.

## Live demo

The "Live demo cell" shows one matched comparison (store 367, UPC 1111009477, 2009 Q1). To show the
dashboard reading live data:

```
python demo.py add       # commits +10 units to one week; press "Refresh data": 47 units, +74.8%
python demo.py reset     # puts the original values back; press "Refresh data": 37 units, +37.6%
python demo.py check     # totals: 524950 | 10293354 | 27927722.58
python demo.py reload    # built-in database only: reload everything from the data file
```

`demo.py` runs the statements from `demo_commit_and_reset.sql` as written. The dashboard itself
never writes: it connects read-only.

## Use your own PostgreSQL instead (optional)

To read from a PostgreSQL you already have (for example after restoring
`data/supermarket_promotions.backup` in pgAdmin), copy `.env.example` to `.env` and fill it in:

```
PGHOST=localhost
PGPORT=5432
PGDATABASE=sqlpresdemo
PGUSER=postgres
PGPASSWORD=your-password
```

When `PGDATABASE` is set, the dashboard uses that database; when it is empty or there is no
`.env`, it uses the built-in one. `.env` is git-ignored.

## What's in here

| File | What it is |
|---|---|
| `app.py` | The dashboard |
| `dashboard_core.py` | Database connection (built-in or yours), query loading, number formats |
| `dashboard_queries.sql` | The team's queries, one per panel (`-- name: <panel_id>`), unchanged |
| `simulator_queries.sql` | Two extra read-only queries for the "Plan a promotion" section |
| `data/supermarket.sql.gz` | The `supermarket` schema with all data (plain SQL dump, 5 MB) |
| `data/supermarket_promotions.backup` | The same database as a pgAdmin backup |
| `check_acceptance.py`, `expected_results.txt` | Number check |
| `demo.py`, `demo_commit_and_reset.sql`, `live_demo_final.sql` | Live demo scripts |
| `DASHBOARD_BRIEF.md` | The brief the dashboard was built from |

The built-in database lives in `~/.kroger_promotions_dashboard/pgdata` (set `KROGER_PGDATA` to move
it). Delete that folder to start from a clean copy of the data.

Source: dunnhumby, *Breakfast at the Frat*. Matched differences, not proven causes. Sales dollars
are revenue, not profit.
