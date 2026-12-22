"""Pull the two most recent 10-K primary documents for a ticker from SEC EDGAR."""
from __future__ import annotations

import gzip
import json
import time
import urllib.request
from pathlib import Path

UA = "risk-factor-diff research admin@example.com"  # SEC asks for a contact-style UA; generic on purpose
RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
_last = [0.0]


def get(url: str) -> bytes:
    wait = 0.15 - (time.time() - _last[0])  # stay well under SEC's 10 req/s
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
    _last[0] = time.time()
    return body


def cached(url: str, name: str) -> bytes:
    RAW.mkdir(parents=True, exist_ok=True)
    p = RAW / name
    if p.exists():
        return p.read_bytes()
    b = get(url)
    p.write_bytes(b)
    return b


def ticker_map() -> dict[str, int]:
    j = json.loads(cached("https://www.sec.gov/files/company_tickers.json", "company_tickers.json"))
    return {v["ticker"].upper(): int(v["cik_str"]) for v in j.values()}


def last_two_10k(cik: int) -> list[dict]:
    j = json.loads(cached(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", f"sub_{cik}.json"))
    r = j["filings"]["recent"]
    out = []
    for form, acc, doc, fdate, rdate in zip(r["form"], r["accessionNumber"], r["primaryDocument"], r["filingDate"], r["reportDate"]):
        if form == "10-K":
            out.append({"accession": acc, "doc": doc, "filed": fdate, "period": rdate})
        if len(out) == 2:
            break
    return out


def fetch_doc(cik: int, f: dict) -> str:
    acc = f["accession"].replace("-", "")
    url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{f['doc']}"
    f["url"] = url
    return cached(url, f"{cik}_{acc}.htm").decode("utf-8", errors="replace")
