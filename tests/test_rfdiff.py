import json
import subprocess
import sys
from pathlib import Path

from rfdiff.diff import diff_headings, similarity, theme_hits
from rfdiff.parse import extract, html_to_blocks, item1a_span, merge_wrapped

ROOT = Path(__file__).resolve().parent.parent
FILLER = "<p>" + "Body text about the risk that runs on for a while. " * 400 + "</p>"


def doc(body: str) -> str:
    toc = "<div>Item 1A. Risk Factors</div><div>Item 1B. Unresolved Staff Comments</div>"
    return f"<html><body>{toc}<div>Item 1A. Risk Factors</div>{body}<div>Item 1B. Unresolved Staff Comments</div><p>tail</p></body></html>"


def heads(n, style="b"):
    return "".join(f"<div><{style}>We may face risk number {i} that could harm our business and results.</{style}></div>{FILLER}" for i in range(n))


def test_toc_is_skipped_and_real_section_found():
    blocks = html_to_blocks(doc(heads(3)))
    s, e = item1a_span(blocks)
    assert blocks[s].text.startswith("Item 1A") and e - s > 3


def test_standalone_bold_and_css_headings():
    r = extract(doc(heads(12)))
    assert r["ok"] and len(r["headings"]) == 12
    css = "".join(f'<div><span style="font-weight:700">Our risk {i} could adversely affect our results of operations.</span></div>{FILLER}' for i in range(11))
    assert len(extract(doc(css))["headings"]) == 11


def test_run_in_heading():
    body = "".join(f"<p><b>Our strategy {i} requires large investments and may not pay off.</b> Plain body text follows here.</p>{FILLER}" for i in range(10))
    r = extract(doc(body))
    assert r["headings"][0] == "Our strategy 0 requires large investments and may not pay off."


def test_wrapped_heading_is_merged_but_category_label_is_not():
    blocks = html_to_blocks("<div><b>Risks Related to Our Business</b></div>"
                            "<div><b>Our restructuring activities may be disruptive to our operations and harm our business,</b></div>"
                            "<div><b>and the savings may not be achieved.</b></div>")
    m = merge_wrapped(blocks)
    assert [b.text for b in m] == ["Risks Related to Our Business",
                                   "Our restructuring activities may be disruptive to our operations and harm our business, and the savings may not be achieved."]


def test_bullets_and_hidden_text_ignored():
    body = '<div style="display:none"><b>Hidden heading that should never be counted as a risk factor.</b></div>' + \
           "<div><b>\u2022 Summary bullet that repeats a risk factor heading in short form.</b></div>" + heads(10)
    r = extract(doc(body))
    assert len(r["headings"]) == 10


def test_short_section_fails_gate():
    r = extract(doc(heads(2)))
    assert not r["ok"]


def test_diff_classes():
    prior = ["We face intense competition across all markets for our products.",
             "Our focus on cloud services presents execution risks.",
             "Climate change may have a long-term impact on our business."]
    cur = ["We face intense competition across all markets for our products.",
           "Our focus on cloud and AI services presents execution and competitive risks.",
           "Our share repurchase program may not result in benefits to stockholder value."]
    d = diff_headings(prior, cur)
    assert d["n_same"] == 1 and len(d["reworded"]) == 1 and len(d["new"]) == 1 and len(d["removed"]) == 1
    assert d["new"][0]["heading"].startswith("Our share repurchase")
    assert similarity("a b c", "") == 0.0


def test_theme_hits():
    h = theme_hits(["Issues related to artificial intelligence may harm us.", "Tariffs could hurt margins.", "Rain."])
    assert h["AI"] == 1 and h["tariffs/trade"] == 1 and h["cybersecurity"] == 0


def test_summary_rebuilds_offline_from_committed_headings():
    """results/summary.json must be exactly what data/headings produces (no network)."""
    sys.path.insert(0, str(ROOT))
    import run
    tickers = [l.split("#")[0].strip() for l in (ROOT / "tickers.txt").read_text().splitlines() if l.split("#")[0].strip()]
    rebuilt = run.summarize(tickers)["summary"]
    saved = json.loads((ROOT / "results" / "summary.json").read_text())
    for k, v in rebuilt.items():
        assert saved[k] == v, k


def test_readme_numbers_match_results():
    r = subprocess.run([sys.executable, str(ROOT / "check_readme.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
