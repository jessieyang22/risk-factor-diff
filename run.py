"""Build risk factor prep sheets for a ticker list and write results/.

    python run.py                 # default universe in tickers.txt
    python run.py IAC RELY        # specific tickers
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

from rfdiff import fetch
from rfdiff.diff import THEMES, diff_headings, theme_hits
from rfdiff.parse import extract

ROOT = Path(__file__).resolve().parent
HEAD = ROOT / "data" / "headings"
RES = ROOT / "results"


def sheet_md(t: str, meta: dict, d: dict) -> str:
    lines = [f"# {t} risk factor prep sheet", "",
             f"10-K for period {meta['current']['period']} (filed {meta['current']['filed']}) vs period {meta['prior']['period']} (filed {meta['prior']['filed']}).",
             f"Source: {meta['current']['url']}", "",
             f"{d['n_current']} headings this year, {d['n_prior']} last year. {len(d['new'])} new, {len(d['reworded'])} reworded, {len(d['removed'])} dropped.", ""]
    lines.append("## New this year")
    lines += [f"- {x['heading']}" for x in d["new"]] or ["- none"]
    lines += ["", "## Reworded (old wording, then new)"]
    for x in d["reworded"]:
        lines += [f"- WAS {x['prior']}", f"  NOW {x['heading']}"]
    if not d["reworded"]:
        lines.append("- none")
    lines += ["", "## Dropped since last year"]
    lines += [f"- {x['heading']}" for x in d["removed"]] or ["- none"]
    return "\n".join(lines) + "\n"


def process(t: str, tmap: dict) -> dict:
    cik = tmap.get(t)
    if cik is None:
        return {"ticker": t, "ok": False, "reason": "ticker not in SEC map"}
    fs = fetch.last_two_10k(cik)
    if len(fs) < 2:
        return {"ticker": t, "ok": False, "reason": "fewer than two 10-Ks in recent filings"}
    cur, pri = fs
    ec = extract(fetch.fetch_doc(cik, cur))
    ep = extract(fetch.fetch_doc(cik, pri))
    HEAD.mkdir(parents=True, exist_ok=True)
    (HEAD / f"{t}.json").write_text(json.dumps({"ticker": t, "cik": cik, "current": {**cur, **ec}, "prior": {**pri, **ep}}, indent=1))
    if not (ec["ok"] and ep["ok"]):
        return {"ticker": t, "ok": False, "reason": f"current: {ec['reason'] or 'ok'}, prior: {ep['reason'] or 'ok'}"}
    return {"ticker": t, "ok": True}


def summarize(tickers: list[str]) -> dict:
    """Rebuild every number from data/headings (no network)."""
    rows, sheets = [], {}
    themes_now = {k: 0 for k in THEMES}
    themes_then = {k: 0 for k in THEMES}
    for t in tickers:
        p = HEAD / f"{t}.json"
        if not p.exists():
            continue
        j = json.loads(p.read_text())
        if not (j["current"]["ok"] and j["prior"]["ok"]):
            continue
        d = diff_headings(j["prior"]["headings"], j["current"]["headings"])
        sheets[t] = sheet_md(t, j, d)
        hn, hp = theme_hits(j["current"]["headings"]), theme_hits(j["prior"]["headings"])
        for k in THEMES:
            themes_now[k] += hn[k] > 0
            themes_then[k] += hp[k] > 0
        rows.append({"ticker": t, "n_prior": d["n_prior"], "n_current": d["n_current"], "new": len(d["new"]),
                     "reworded": len(d["reworded"]), "removed": len(d["removed"]), "pct_new": d["pct_new"],
                     "pct_changed": d["pct_changed"], "words_prior": j["prior"]["words"], "words_current": j["current"]["words"],
                     "ai_headings_current": hn["AI"], "ai_headings_prior": hp["AI"]})
    n = len(rows)
    tot_cur = sum(r["n_current"] for r in rows)
    tot_new = sum(r["new"] for r in rows)
    tot_rew = sum(r["reworded"] for r in rows)
    summary = {
        "companies_parsed": n,
        "headings_current_total": tot_cur,
        "headings_new_total": tot_new,
        "headings_reworded_total": tot_rew,
        "headings_removed_total": sum(r["removed"] for r in rows),
        "pct_headings_unchanged": round(100 * (tot_cur - tot_new - tot_rew) / tot_cur, 1) if tot_cur else 0,
        "median_new_per_company": statistics.median(r["new"] for r in rows) if rows else 0,
        "median_pct_changed": statistics.median(r["pct_changed"] for r in rows) if rows else 0,
        "companies_with_zero_new": sum(1 for r in rows if r["new"] == 0),
        "median_item1a_words_current": statistics.median(r["words_current"] for r in rows) if rows else 0,
        "median_flagged_per_company": statistics.median(r["new"] + r["reworded"] + r["removed"] for r in rows) if rows else 0,
        "median_headings_current": statistics.median(r["n_current"] for r in rows) if rows else 0,
        "companies_ai_heading_current": themes_now["AI"],
        "companies_ai_heading_prior": themes_then["AI"],
        "companies_by_theme_current": themes_now,
        "companies_by_theme_prior": themes_then,
    }
    return {"summary": summary, "rows": rows, "sheets": sheets}


def main(argv: list[str]) -> None:
    tickers = argv or [l.split("#")[0].strip().upper() for l in (ROOT / "tickers.txt").read_text().splitlines() if l.split("#")[0].strip()]
    tmap = fetch.ticker_map()
    status = []
    for t in tickers:
        try:
            s = process(t, tmap)
        except Exception as e:  # keep going, record the failure
            s = {"ticker": t, "ok": False, "reason": f"error: {e}"}
        status.append(s)
        print(t, "ok" if s["ok"] else s["reason"], flush=True)
    out = summarize(tickers)
    RES.mkdir(exist_ok=True)
    (RES / "sheets").mkdir(exist_ok=True)
    out["summary"]["tickers_attempted"] = len(tickers)
    out["summary"]["tickers_failed"] = [s for s in status if not s["ok"]]
    (RES / "summary.json").write_text(json.dumps(out["summary"], indent=1))
    with open(RES / "by_company.csv", "w") as f:
        cols = list(out["rows"][0].keys())
        f.write(",".join(cols) + "\n")
        for r in out["rows"]:
            f.write(",".join(str(r[c]) for c in cols) + "\n")
    for t, md in out["sheets"].items():
        (RES / "sheets" / f"{t}.md").write_text(md)
    print(json.dumps({k: v for k, v in out["summary"].items() if k != "tickers_failed"}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
