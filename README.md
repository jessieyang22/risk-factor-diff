# risk-factor-diff

A one-page "what changed" sheet for any US company's 10-K risk factors, built from free SEC EDGAR data. It pulls a company's last two 10-Ks, finds the Item 1A risk factor headings, and lists the ones that are new, reworded, or dropped since last year.

## Why I built this

[Trata](https://www.trata.com/) (YC W25, New York) runs a library of anonymous one-on-one conversations between buy-side analysts. Its site says the library covers 4,000+ tickers with 250+ fund contributors. Its [Launch YC post](https://www.ycombinator.com/companies/trata) says an analyst often needs "at least 3 hours" to find a company's key narratives.

Risk factors are where a company has to put a new worry in writing. The section is long, though, and almost all of it is copied from the year before. This tool cuts it down to the handful of lines that moved, so an analyst can walk into a conversation already knowing what management started worrying about this year. A sheet like this could sit next to each ticker's transcripts.

## What it does

1. `rfdiff/fetch.py` looks up the CIK and the last two 10-K filings in the SEC submissions API, then downloads each primary document (cached in `data/raw/`, not committed).
2. `rfdiff/parse.py` cuts the HTML into text blocks and records how much of each block is bold or italic. It takes the longest "Item 1A" to "Item 1B/1C/2" span (the first hit is usually the table of contents). Headings are blocks that are all bold or italic, or a bold or italic sentence that opens a paragraph (Microsoft writes them this way). Headings split across one div per printed line get glued back together. Summary bullets and hidden XBRL text are skipped. A filing fails the gate if Item 1A has under 3,000 words or under 10 headings, and the failure is recorded rather than dropped.
3. `rfdiff/diff.py` matches each heading to its closest heading from last year (the better of token Jaccard and a token sequence ratio). Under 0.5 counts as new, 0.5 to 0.9 as reworded, and 0.9+ as unchanged. Last year's headings with no match over 0.5 count as dropped.
4. `run.py` writes `results/sheets/<TICKER>.md` (the prep sheet), `results/by_company.csv`, and `results/summary.json`. The extracted headings are committed in `data/headings/`, so every number rebuilds offline.

## How to run

```
python3.12 -m venv .venv && .venv/bin/pip install pytest
.venv/bin/python run.py                 # the tickers in tickers.txt
.venv/bin/python run.py RELY MSFT       # any tickers
.venv/bin/python -m pytest -q && .venv/bin/python check_readme.py
```

No API key is needed. Requests go to sec.gov and data.sec.gov with a generic User-Agent, paced under SEC's 10 requests per second.

## Sample sheet (RELY, Remitly, one of the tickers on Trata's site)

From `results/sheets/RELY.md`, FY2025 10-K vs FY2024 10-K:

- New. "The liquidity product we offer exposes us to financial losses and if a substantial number of our customers do not repay the cross-border payment advances provided..."
- New. "We cannot guarantee that our share repurchase program will be fully consummated..."
- Reworded. "We have a history of operating losses and there is no assurance that our business will become consistently profitable" became "In prior periods, we have experienced operating losses, and there is no assurance that our business will remain profitable."

## Results

I ran it on 42 US tech and internet 10-K filers (`tickers.txt`) and 40 parsed cleanly. INTC labels its risk section in a way the parser does not find, and ROKU was not in SEC's ticker map on the run date. Both are listed in `summary.json`.

Across the 40 companies, the median Item 1A runs 19705 words and has 44 headings. 87.6 percent of this year's 1801 headings were unchanged from last year. The median company had 6 flagged headings (new, reworded, or dropped). That is the reading list the sheet hands an analyst instead of the full section. 12 companies added no new heading at all.

AI is the clearest shift. 36 of the 40 companies now have at least one risk factor heading that names AI, up from 29 a year earlier. Tariff and trade headings went from 10 companies to 14.

I hand-checked a random sample of 20 headings the tool flagged as new against the closest prior heading (`data/handcheck.csv`). 11 were new topics, such as Remitly's buyback, Oracle's preferred stock and ATM program, and Qualcomm's AI focus. 9 were rewordings of an existing risk that fell under the match cutoff, such as Microsoft's outage heading. So treat "new" as "changed enough to read", and read the closest prior heading the sheet prints next to it.

## Headline numbers

These rows are checked against `results/summary.json` and `data/handcheck.csv` by `check_readme.py`.

| key | value |
|---|---|
| `tickers_attempted` | 42 |
| `companies_parsed` | 40 |
| `tickers_failed_count` | 2 |
| `median_item1a_words_current` | 19705 |
| `median_headings_current` | 44 |
| `headings_current_total` | 1801 |
| `pct_headings_unchanged` | 87.6 |
| `headings_new_total` | 89 |
| `headings_reworded_total` | 134 |
| `headings_removed_total` | 73 |
| `median_flagged_per_company` | 6 |
| `companies_with_zero_new` | 12 |
| `companies_ai_heading_current` | 36 |
| `companies_ai_heading_prior` | 29 |
| `theme_current:tariffs/trade` | 14 |
| `theme_prior:tariffs/trade` | 10 |
| `handcheck_sampled` | 20 |
| `handcheck_new_topic` | 11 |
| `handcheck_reworded_existing` | 9 |

## Limits

- Headings only. A risk factor whose body text changed under the same heading shows as unchanged.
- The heading test depends on bold or italic styling. Filers that style headings some other way (INTC here) fail the gate instead of giving a wrong answer.
- The 0.5 and 0.9 match lines are hand-picked. About half of the "new" flags in the hand check were rewordings, so the new list over-flags rather than misses.
- Theme counts are keyword matches on headings (see `THEMES` in `rfdiff/diff.py`), not a reading of the text.
- 40 large tech and internet names is a small, non-random set. This is a prep tool, not a signal.

## Data

SEC EDGAR filings are public. Only the extracted headings and derived counts are committed. Code is MIT licensed.
