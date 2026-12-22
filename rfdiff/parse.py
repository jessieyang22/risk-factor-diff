"""Turn a 10-K HTML document into Item 1A risk factor headings.

Stdlib only. The idea: walk the HTML, cut it into text blocks (div, p, td,
li, br), and for every block remember how much of its text sat inside bold
or italic styling. Risk factor headings in modern 10-Ks are almost always a
fully bold or fully italic sentence, so "emphasized block of 8+ words inside
Item 1A" is the heading test.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass
from html.parser import HTMLParser

BLOCK_TAGS = {"div", "p", "td", "li", "tr", "table", "h1", "h2", "h3", "h4", "h5", "h6", "br"}
BOLD_TAGS = {"b", "strong"}
ITALIC_TAGS = {"i", "em"}
SKIP_TAGS = {"script", "style", "head", "title"}
BOLD_RE = re.compile(r"font-weight\s*:\s*(bold|[6-9]00)", re.I)
ITALIC_RE = re.compile(r"font-style\s*:\s*italic", re.I)
HIDDEN_RE = re.compile(r"display\s*:\s*none", re.I)


@dataclass
class Block:
    text: str
    emph_ratio: float  # share of non-space chars that were bold or italic
    lead: str = ""  # emphasized run at the start of the block (run-in heading)

    @property
    def words(self) -> int:
        return len(self.text.split())


class _BlockParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[Block] = []
        self._stack: list[tuple[str, bool, bool]] = []  # (tag, emph, hidden)
        self._chars: list[tuple[str, bool]] = []
        self._skip = 0

    # emphasis/hidden state is inherited down the stack
    def _emph(self) -> bool:
        return any(e for _, e, _ in self._stack)

    def _hidden(self) -> bool:
        return any(h for _, _, h in self._stack)

    def _flush(self) -> None:
        if not self._chars:
            return
        text = "".join(c for c, _ in self._chars)
        text = re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()
        nonspace = [(c, e) for c, e in self._chars if not c.isspace() and c != "\xa0"]
        if text and nonspace:
            ratio = sum(1 for _, e in nonspace if e) / len(nonspace)
            # leading emphasized run, skipping leading whitespace
            k = 0
            while k < len(self._chars) and (self._chars[k][0].isspace() or self._chars[k][0] == "\xa0"):
                k += 1
            lead = []
            while k < len(self._chars) and self._chars[k][1]:
                lead.append(self._chars[k][0])
                k += 1
            lead_s = re.sub(r"\s+", " ", "".join(lead).replace("\xa0", " ")).strip()
            self.blocks.append(Block(text, ratio, lead_s))
        self._chars = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in SKIP_TAGS:
            self._skip += 1
            return
        if tag in BLOCK_TAGS:
            self._flush()
        if tag == "br":
            return
        style = dict(attrs).get("style") or ""
        emph = tag in BOLD_TAGS or tag in ITALIC_TAGS or bool(BOLD_RE.search(style)) or bool(ITALIC_RE.search(style))
        hidden = bool(HIDDEN_RE.search(style)) or tag == "ix:header"
        self._stack.append((tag, emph, hidden))

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in SKIP_TAGS:
            self._skip = max(0, self._skip - 1)
            return
        # pop to the matching tag (HTML in filings is not always well formed)
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i][0] == tag:
                del self._stack[i:]
                break
        if tag in BLOCK_TAGS:
            self._flush()

    def handle_data(self, data):
        if self._skip or self._hidden():
            return
        e = self._emph()
        self._chars.extend((c, e) for c in data)

    def close(self):
        super().close()
        self._flush()


def html_to_blocks(doc: str) -> list[Block]:
    p = _BlockParser()
    p.feed(doc)
    p.close()
    return p.blocks


ITEM1A_RE = re.compile(r"^\s*(part\s*i\s*[.,:]?\s*)?item\s*1a\s*[.:\-\u2014\u2013]?\s*(risk\s*factors)?", re.I)
END_RE = re.compile(r"^\s*(part\s*i{1,2}\s*[.,:]?\s*)?item\s*(1b|1c|2)\s*[.:\-\u2014\u2013]?", re.I)


def item1a_span(blocks: list[Block]) -> tuple[int, int] | None:
    """Return (start, end) block indexes of the Item 1A section.

    The first "Item 1A" hit is usually the table of contents, so we take the
    candidate span with the most words.
    """
    starts = [i for i, b in enumerate(blocks) if ITEM1A_RE.match(b.text) and b.words <= 12]
    best = None
    best_words = 0
    for s in starts:
        e = next((j for j in range(s + 1, len(blocks)) if END_RE.match(blocks[j].text) and blocks[j].words <= 15), len(blocks))
        w = sum(b.words for b in blocks[s:e])
        if w > best_words:
            best, best_words = (s, e), w
    return best


def heading_of(b: Block, min_words: int = 8, max_words: int = 120) -> str | None:
    """Return the heading text in a block, or None.

    Two styles show up in 10-Ks. A standalone heading is a block that is all
    bold or italic. A run-in heading is a bold or italic sentence at the start
    of a paragraph, followed by plain body text.
    """
    if b.emph_ratio >= 0.9:
        cand = b.text
    elif b.lead and b.lead.rstrip().endswith((".", ".\u201d", ".\"")):
        cand = b.lead
    else:
        return None
    n = len(cand.split())
    if not (min_words <= n <= max_words):
        return None
    t = cand.lower()
    if t.startswith("table of contents") or re.fullmatch(r"[\d\s]+", t):
        return None
    # bullets in a "summary risk factors" list and the boilerplate intro are not headings
    if cand.lstrip()[:1] in "\u2022\u25cf\u00b7-" or "carefully consider" in t:
        return None
    return cand


def merge_wrapped(section: list[Block]) -> list[Block]:
    """Join headings that the filer split into one block per printed line.

    Some 10-Ks (MTCH's FY2025 one, for example) put every line of a bold
    heading in its own div. Two all-emphasized blocks are glued together when
    the second starts lowercase, or when the first is long (12+ words) and
    has not ended its sentence yet. Short unpunctuated blocks are left alone
    because those are usually category labels like "Risks Related to Our
    Business".
    """
    out: list[Block] = []
    for b in section:
        if out and b.emph_ratio >= 0.9 and out[-1].emph_ratio >= 0.9:
            prev = out[-1]
            ends = prev.text.rstrip().endswith((".", ".\u201d", ".\"", "?"))
            if not ends and (b.text[:1].islower() or prev.words >= 12):
                out[-1] = Block(prev.text + " " + b.text, 1.0, prev.text + " " + b.text)
                continue
        out.append(b)
    return out


def extract(doc: str) -> dict:
    """Return {'words': int, 'headings': [str], 'ok': bool, 'reason': str}."""
    blocks = html_to_blocks(doc)
    span = item1a_span(blocks)
    if span is None:
        return {"words": 0, "headings": [], "ok": False, "reason": "no Item 1A section found"}
    s, e = span
    section = merge_wrapped(blocks[s + 1 : e])
    words = sum(b.words for b in section)
    heads = []
    seen = set()
    for b in section:
        h = heading_of(b)
        if h:
            h = html.unescape(h)
            if h not in seen:
                heads.append(h)
                seen.add(h)
    ok, reason = True, ""
    if words < 3000:
        ok, reason = False, f"Item 1A only {words} words"
    elif len(heads) < 10:
        ok, reason = False, f"only {len(heads)} headings found"
    return {"words": words, "headings": heads, "ok": ok, "reason": reason}
