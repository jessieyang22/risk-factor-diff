"""Fail if any headline number in README.md differs from what the code wrote.

Checks two things.
1. Every row of the "Headline numbers" table (| key | value |) matches
   results/summary.json, or data/handcheck.csv for the handcheck_* keys.
2. Every number in the "Results" prose section appears somewhere in that
   table, so the prose can't drift from the table either.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def truth() -> dict[str, float]:
    s = json.loads((ROOT / "results" / "summary.json").read_text())
    t = {k: float(v) for k, v in s.items() if isinstance(v, (int, float))}
    for k, v in s["companies_by_theme_current"].items():
        t[f"theme_current:{k}"] = float(v)
    for k, v in s["companies_by_theme_prior"].items():
        t[f"theme_prior:{k}"] = float(v)
    t["tickers_failed_count"] = float(len(s["tickers_failed"]))
    rows = list(csv.DictReader(open(ROOT / "data" / "handcheck.csv")))
    t["handcheck_sampled"] = float(len(rows))
    t["handcheck_new_topic"] = float(sum(r["label"] == "new_topic" for r in rows))
    t["handcheck_reworded_existing"] = float(sum(r["label"] == "reworded_existing" for r in rows))
    return t


def main() -> int:
    readme = (ROOT / "README.md").read_text()
    t = truth()
    table = re.search(r"## Headline numbers\n(.*?)\n## ", readme, re.S)
    if not table:
        print("FAIL: no Headline numbers section")
        return 1
    errors, seen = [], {}
    for key, val in re.findall(r"^\|\s*`([^`]+)`\s*\|\s*([\d.]+)\s*\|", table.group(1), re.M):
        seen[key] = float(val)
        if key not in t:
            errors.append(f"unknown key {key}")
        elif abs(t[key] - float(val)) > 1e-9:
            errors.append(f"{key}: README {val} vs results {t[key]}")
    if len(seen) < 10:
        errors.append(f"only {len(seen)} rows in the table")
    prose = re.search(r"## Results\n(.*?)\n## ", readme, re.S)
    allowed = {v for v in seen.values()}
    if prose:
        for num in re.findall(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w])", prose.group(1)):
            if float(num) not in allowed and num not in {"10", "1"}:  # "10-K", "Item 1A"
                errors.append(f"prose number {num} not in the table")
    else:
        errors.append("no Results section")
    for e in errors:
        print("FAIL:", e)
    if errors:
        return 1
    print(f"README OK: {len(seen)} table numbers match results/summary.json and data/handcheck.csv, prose numbers all in table")
    return 0


if __name__ == "__main__":
    sys.exit(main())
