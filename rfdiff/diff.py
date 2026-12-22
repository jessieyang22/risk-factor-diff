"""Match this year's risk factor headings to last year's."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

STOP = set("a an the of to and or in on for our we us is are be by with as may could from that this its it which".split())

NEW_BELOW = 0.5      # best match under this -> new heading
SAME_AT = 0.9        # best match at or over this -> unchanged


def tokens(s: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", s.lower()) if t not in STOP]


def similarity(a: str, b: str) -> float:
    """Blend of token-set Jaccard and sequence ratio, 0..1."""
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    sa, sb = set(ta), set(tb)
    jac = len(sa & sb) / len(sa | sb)
    seq = SequenceMatcher(None, ta, tb, autojunk=False).ratio()
    return max(jac, seq)


def best_match(h: str, pool: list[str]) -> tuple[float, str | None]:
    best, arg = 0.0, None
    for p in pool:
        s = similarity(h, p)
        if s > best:
            best, arg = s, p
    return best, arg


def diff_headings(prior: list[str], current: list[str]) -> dict:
    new, reworded, same = [], [], []
    for h in current:
        s, m = best_match(h, prior)
        if s < NEW_BELOW:
            new.append({"heading": h, "closest_prior": m, "score": round(s, 3)})
        elif s < SAME_AT:
            reworded.append({"heading": h, "prior": m, "score": round(s, 3)})
        else:
            same.append(h)
    removed = []
    for p in prior:
        s, m = best_match(p, current)
        if s < NEW_BELOW:
            removed.append({"heading": p, "closest_current": m, "score": round(s, 3)})
    n = len(current)
    return {
        "n_prior": len(prior),
        "n_current": n,
        "new": new,
        "reworded": reworded,
        "removed": removed,
        "n_same": len(same),
        "pct_new": round(100 * len(new) / n, 1) if n else 0.0,
        "pct_changed": round(100 * (len(new) + len(reworded)) / n, 1) if n else 0.0,
    }


THEMES = {
    "AI": r"\b(artificial intelligence|generative ai|\bai\b|machine learning|large language model)",
    "tariffs/trade": r"\b(tariff|trade polic|trade war|export control)",
    "cybersecurity": r"\b(cyber|ransomware|security breach|data breach)",
    "climate": r"\b(climate|sustainability|esg)\b",
    "interest rates/inflation": r"\b(inflation|interest rate)",
}


def theme_hits(headings: list[str]) -> dict[str, int]:
    out = {}
    for k, pat in THEMES.items():
        r = re.compile(pat, re.I)
        out[k] = sum(1 for h in headings if r.search(h))
    return out
