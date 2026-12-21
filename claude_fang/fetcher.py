"""Zero-API web page fetcher with boilerplate stripping and concise highlight extraction."""

from __future__ import annotations

import html
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from html.parser import HTMLParser

USER_AGENT = "claude-fang/0.1.0 (+https://github.com/Gipppp121/claude-fang)"

SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "header", "aside", "iframe", "form"}
BLOCK_TAGS = {"p", "li", "h1", "h2", "h3", "h4", "blockquote", "article", "section", "tr", "div", "dd", "dt"}


class _CleanTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._in_title = False
        self.title_parts: list[str] = []
        self.meta_description: str = ""
        self._current_block: list[str] = []
        self.blocks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in SKIP_TAGS:
            self._skip_depth += 1
            return
        if t == "title" and self._skip_depth == 0:
            self._in_title = True
        if t == "meta":
            attr_map = {k.lower(): (v or "") for k, v in attrs}
            if attr_map.get("name", "").lower() in {"description", "og:description"} and not self.meta_description:
                self.meta_description = attr_map.get("content", "").strip()
        if t in BLOCK_TAGS and self._skip_depth == 0:
            self._flush_block()

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if t == "title":
            self._in_title = False
        if t in BLOCK_TAGS and self._skip_depth == 0:
            self._flush_block()

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_title:
            self.title_parts.append(data)
            return
        self._current_block.append(data)

    def _flush_block(self) -> None:
        if not self._current_block:
            return
        joined = re.sub(r"\s+", " ", "".join(self._current_block)).strip()
        if len(joined) >= 35:
            self.blocks.append(joined)
        self._current_block = []

    def finalize(self) -> None:
        self._flush_block()


@dataclass
class FetchResult:
    url: str
    status: int
    title: str
    description: str
    highlights: list[str]
    raw_bytes: int
    raw_tokens_est: int
    highlight_tokens_est: int
    reduction_pct: float


def estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4)


def _score_sentence(s: str) -> float:
    length = len(s)
    if length < 45 or length > 340:
        return 0.0
    score = 1.0
    if 80 <= length <= 220:
        score += 1.5
    if re.search(r"\b\d+(?:\.\d+)?%?\b", s):
        score += 1.4
    if re.search(r"\b202[3-9]\b", s):
        score += 1.2
    if re.search(r"\b(API|CLI|LLM|MCP|RAG|JSON|Markdown|Obsidian|Claude|GitHub|arXiv|agent|token|benchmark)\b", s, re.I):
        score += 1.2
    if re.search(r"\b(cookie|privacy policy|sign in|subscribe|all rights reserved|javascript)\b", s, re.I):
        score -= 4.0
    return score


def extract_highlights(raw_html: str, max_highlights: int = 5) -> tuple[str, str, list[str], int, int, float]:
    parser = _CleanTextParser()
    parser.feed(raw_html)
    parser.finalize()

    title = re.sub(r"\s+", " ", html.unescape("".join(parser.title_parts))).strip() or "(untitled)"
    description = re.sub(r"\s+", " ", html.unescape(parser.meta_description)).strip()

    candidates: list[tuple[float, int, str]] = []
    seen_norm: set[str] = set()
    order = 0
    for block in parser.blocks:
        for sent in re.split(r"(?<=[.!?])\s+", block):
            clean = sent.strip()
            norm = re.sub(r"\W+", "", clean.lower())[:60]
            if not norm or norm in seen_norm:
                continue
            seen_norm.add(norm)
            sc = _score_sentence(clean)
            if sc > 0:
                candidates.append((sc, order, clean))
                order += 1

    top = sorted(candidates, key=lambda x: (-x[0], x[1]))[:max_highlights]
    top_ordered = [c[2] for c in sorted(top, key=lambda x: x[1])]

    if not top_ordered and description:
        top_ordered = [description]

    raw_tokens = estimate_tokens(raw_html)
    highlight_text = "\n".join([title, description, *top_ordered])
    highlight_tokens = estimate_tokens(highlight_text)
    reduction_pct = max(0.0, round((1.0 - (highlight_tokens / max(1, raw_tokens))) * 100.0, 1))
    return title, description, top_ordered, raw_tokens, highlight_tokens, reduction_pct


def fetch_url(url: str, max_highlights: int = 5, timeout: int = 12) -> FetchResult:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        status = getattr(resp, "status", 200)
        raw_bytes = resp.read(1_500_000)
        charset = resp.headers.get_content_charset() or "utf-8"
        text = raw_bytes.decode(charset, errors="replace")

    title, desc, highlights, raw_tok, hl_tok, reduction = extract_highlights(text, max_highlights=max_highlights)
    return FetchResult(
        url=url,
        status=status,
        title=title,
        description=desc,
        highlights=highlights,
        raw_bytes=len(raw_bytes),
        raw_tokens_est=raw_tok,
        highlight_tokens_est=hl_tok,
        reduction_pct=reduction,
    )


def check_url_status(url: str, timeout: int = 8) -> tuple[int, str]:
    """Return (http_status, note). Uses HEAD with GET fallback."""
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return getattr(resp, "status", 200), "OK"
        except urllib.error.HTTPError as e:
            if method == "HEAD" and e.code in {403, 405, 501}:
                continue
            return e.code, f"HTTP {e.code}"
        except Exception as e:
            return 0, str(e)[:80]
    return 0, "unreachable"
