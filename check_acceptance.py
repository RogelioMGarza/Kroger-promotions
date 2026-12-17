"""Check the dashboard's numbers against the brief.

1. Runs every query in dashboard_queries.sql (same code the app uses) and compares
   every cell with expected_results.txt.
2. Checks the acceptance bullets of DASHBOARD_BRIEF.md as the dashboard formats them.

Run:  python check_acceptance.py      (exit code 0 = all match)
"""
from __future__ import annotations

import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

import dashboard_core as core
from dashboard_core import count, dollars, pct

EXPECTED = Path(__file__).resolve().parent / "expected_results.txt"


def parse_psql(path: Path) -> list[tuple[list[str], list[list[str]]]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    blocks, i = [], 0
    while i < len(lines):
        if i + 1 < len(lines) and "|" in lines[i] and set(lines[i + 1].strip()) <= set("-+") and lines[i + 1].strip():
            header = [h.strip() for h in lines[i].split("|")]
            rows, i = [], i + 2
            while not lines[i].startswith("("):
                rows.append([c.strip() for c in lines[i].split("|")])
                i += 1
            blocks.append((header, rows))
        i += 1
    return blocks


def same(expected: str, actual) -> bool:
    if actual is None or (isinstance(actual, float) and actual != actual):  # SQL NULL (None or NaN)
        return expected == ""
    if isinstance(actual, (int, float, Decimal)) and not isinstance(actual, bool):
        try:
            return Decimal(expected) == Decimal(str(actual))
        except InvalidOperation:
            return False
    return expected == str(actual)


def main() -> int:
    failures = 0
    data = core.run_all(core.connection_settings())
    blocks = parse_psql(EXPECTED)
    names = list(core.load_queries())
    print(f"Part 1: {len(names)} queries vs {len(blocks)} expected tables in {EXPECTED.name}")
    if len(names) != len(blocks):
        print("  FAIL: different number of tables")
        failures += 1
    for name, (header, rows) in zip(names, blocks):
        df = data[name]
        problems = []
        if list(df.columns) != header:
            problems.append(f"columns {list(df.columns)} != {header}")
        if len(df) != len(rows):
            problems.append(f"{len(df)} rows, expected {len(rows)}")
        cells = 0
        for r, (exp_row, act_row) in enumerate(zip(rows, df.itertuples(index=False))):
            for c, (e, a) in enumerate(zip(exp_row, act_row)):
                cells += 1
                if not same(e, a):
                    problems.append(f"row {r + 1} {header[c]}: got {a!r}, expected {e!r}")
        status = "ok  " if not problems else "FAIL"
        print(f"  {status} {name:28s} {len(df):3d} rows, {cells:4d} cells")
        for p in problems[:10]:
            print(f"         {p}")
        failures += bool(problems)

    # ---- Part 2: the acceptance bullets, formatted the way the dashboard shows them
    def row(df, **eq):
        m = df
        for k, v in eq.items():
            m = m[m[k].isna()] if v is None else m[m[k] == v]
        assert len(m) == 1, f"expected one row for {eq}, got {len(m)}"
        return m.iloc[0]

    k = data["kpi_totals"].iloc[0]
    q0 = row(data["q0_simple_vs_matched"], promotion_format="Display only")
    q1 = data["q1_format_by_category"]
    q1a = row(data["q1_format_all_categories"], promotion_format="Display + circular")
    q2 = row(data["q2_discount_bands_matched"], category="Pretzels",
             promotion_format="Price reduction only", discount_band="20% or more")
    q3 = row(data["q3_baskets_vs_depth"], category=None, promotion_format="Display + circular")
    d = data["demo_cell"].iloc[0]
    dc = lambda cat: pct(row(q1, category=cat, promotion_format="Display + circular")["units_lift_pct"])
    M = core.MINUS
    checks = [
        ("KPI sales rows", count(k["sales_rows"]), "524,950"),
        ("KPI units", count(k["units"]), "10,293,354"),
        ("KPI dollars", dollars(k["dollars"]), "$27,927,722.58"),
        ("KPI dollars card", core.dollars_short(k["dollars"]), "$27.93M"),
        ("KPI products", count(k["products_with_sales"]), "55"),
        ("KPI stores", count(k["stores"]), "77"),
        ("KPI weeks", count(k["weeks"]), "156"),
        ("Q0 Display only simple", pct(q0["simple_pct"]), "+124.8%"),
        ("Q0 Display only matched", pct(q0["matched_pct"]), "+73.8%"),
        ("Q0 caption gap (points)", f"{q0['simple_pct'] - q0['matched_pct']:.0f}", "51"),
        ("Q1 D+C units, cereal", dc("Boxed cereal"), "+352.4%"),
        ("Q1 D+C units, frozen pizza", dc("Frozen pizza"), "+283.1%"),
        ("Q1 D+C units, mouthwash", dc("Mouthwash"), "+253.3%"),
        ("Q1 D+C units, pretzels", dc("Pretzels"), "+160.4%"),
        ("Q1 D+C dollars, all categories", pct(q1a["dollars_lift_pct"]), "+205.8%"),
        ("Q2 Pretzels PR-only 20%+ units", pct(q2["units_lift_pct"]), "+12.1%"),
        ("Q2 Pretzels PR-only 20%+ dollars", pct(q2["dollars_lift_pct"]) + (" loss" if q2["dollars_lift_pct"] < 0 else ""),
         f"{M}8.4% loss"),
        ("Q3 All, D+C more baskets", pct(q3["more_baskets_pct"]), "+278.1%"),
        ("Q3 All, D+C units per basket", pct(q3["more_units_per_basket_pct"]), "+11.4%"),
        ("Demo promoted weeks", count(d["promoted_weeks"]), "2"),
        ("Demo promoted units", count(d["promoted_units"]), "37"),
        ("Demo baseline units", str(d["baseline_units"]), "26.889"),
        ("Demo units lift", pct(d["units_lift_pct"]), "+37.6%"),
        ("Demo promoted dollars", dollars(d["promoted_dollars"]), "$51.43"),
        ("Demo baseline dollars", dollars(d["baseline_dollars"]), "$39.29"),
        ("Demo extra dollars", dollars(d["extra_dollars"], signed=True), "+$12.14"),
    ]
    print(f"\nPart 2: {len(checks)} acceptance values from DASHBOARD_BRIEF.md")
    for label, got, want in checks:
        ok = got == want
        failures += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {label:34s} {got:>16s}   (brief: {want})")

    print("\nALL CHECKS PASS" if failures == 0 else f"\n{failures} CHECK(S) FAILED")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
