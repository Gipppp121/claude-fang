"""$0 open-web search connectors: arXiv Atom API, GitHub Search API, HN Algolia API, and RSS/Atom feeds."""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from claude_fang.fetcher import USER_AGENT

ATOM_NS = {"atom": "http://www.w3.org/2005/Atom"}

DEFAULT_RSS_FEEDS = [
    "https://simonwillison.net/atom/everything/",
    "https://blog.langchain.dev/rss/",
    "https://huggingface.co/blog/feed.xml",
]


@dataclass
class SearchHit:
    source: str
    title: str
    url: str
    published: str
    summary: str
    meta: str = ""


def _http_get_text(url: str, timeout: int = 12, accept: str = "*/*") -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": accept,
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(1_500_000)
        charset = resp.headers.get_content_charset() or "utf-8"
        return raw.decode(charset, errors="replace")


def parse_arxiv_atom(xml_text: str) -> list[SearchHit]:
    root = ET.fromstring(xml_text)
    hits: list[SearchHit] = []
    for entry in root.findall("atom:entry", ATOM_NS):
        title = re.sub(r"\s+", " ", (entry.findtext("atom:title", "", ATOM_NS) or "")).strip()
        summary = re.sub(r"\s+", " ", (entry.findtext("atom:summary", "", ATOM_NS) or "")).strip()
        published = (entry.findtext("atom:published", "", ATOM_NS) or "")[:10]
        url = (entry.findtext("atom:id", "", ATOM_NS) or "").strip()
        authors = [a.findtext("atom:name", "", ATOM_NS) or "" for a in entry.findall("atom:author", ATOM_NS)]
        meta = ", ".join(a for a in authors[:3] if a)
        if len(authors) > 3:
            meta += " et al."
        if title and url:
            hits.append(
                SearchHit(
                    source="arxiv",
                    title=title,
                    url=url,
                    published=published,
                    summary=summary[:220],
                    meta=meta,
                )
            )
    return hits


def search_arxiv(query: str, limit: int = 5, timeout: int = 12) -> list[SearchHit]:
    q = urllib.parse.quote(f"all:{query}")
    url = f"https://export.arxiv.org/api/query?search_query={q}&start=0&max_results={limit}&sortBy=submittedDate&sortOrder=descending"
    return parse_arxiv_atom(_http_get_text(url, timeout=timeout, accept="application/atom+xml"))


def fetch_arxiv_by_id(arxiv_id: str, timeout: int = 20) -> SearchHit | None:
    clean_id = urllib.parse.quote(arxiv_id.strip())
    url = f"https://export.arxiv.org/api/query?id_list={clean_id}"
    hits = parse_arxiv_atom(_http_get_text(url, timeout=timeout, accept="application/atom+xml"))
    return hits[0] if hits else None


def parse_github_search(json_text: str) -> list[SearchHit]:
    data = json.loads(json_text)
    hits: list[SearchHit] = []
    for item in data.get("items", []):
        full_name = item.get("full_name", "")
        desc = (item.get("description") or "").strip()
        stars = item.get("stargazers_count", 0)
        pushed = (item.get("pushed_at") or item.get("updated_at") or "")[:10]
        lang = item.get("language") or "n/a"
        hits.append(
            SearchHit(
                source="github",
                title=full_name,
                url=item.get("html_url", ""),
                published=pushed,
                summary=desc[:220],
                meta=f"★ {stars:,} · {lang}",
            )
        )
    return hits


def search_github(query: str, limit: int = 5, timeout: int = 12) -> list[SearchHit]:
    q = urllib.parse.quote(query)
    url = f"https://api.github.com/search/repositories?q={q}&sort=stars&order=desc&per_page={limit}"
    return parse_github_search(_http_get_text(url, timeout=timeout, accept="application/vnd.github+json"))


def fetch_github_repo(owner_repo: str, timeout: int = 12) -> dict:
    url = f"https://api.github.com/repos/{owner_repo}"
    return json.loads(_http_get_text(url, timeout=timeout, accept="application/vnd.github+json"))


def parse_hn_algolia(json_text: str) -> list[SearchHit]:
    data = json.loads(json_text)
    hits: list[SearchHit] = []
    for item in data.get("hits", []):
        title = (item.get("title") or "").strip()
        if not title:
            continue
        oid = item.get("objectID", "")
        url = item.get("url") or f"https://news.ycombinator.com/item?id={oid}"
        created = (item.get("created_at") or "")[:10]
        pts = item.get("points") or 0
        comments = item.get("num_comments") or 0
        hits.append(
            SearchHit(
                source="hn",
                title=title,
                url=url,
                published=created,
                summary=f"HN discussion: https://news.ycombinator.com/item?id={oid}",
                meta=f"{pts} pts · {comments} comments",
            )
        )
    return hits


def search_hn(query: str, limit: int = 5, timeout: int = 12) -> list[SearchHit]:
    q = urllib.parse.quote(query)
    url = f"https://hn.algolia.com/api/v1/search?query={q}&tags=story&hitsPerPage={limit}"
    return parse_hn_algolia(_http_get_text(url, timeout=timeout, accept="application/json"))


def parse_rss_or_atom(xml_text: str, query: str = "", limit: int = 5) -> list[SearchHit]:
    root = ET.fromstring(xml_text)
    terms = [t.lower() for t in re.findall(r"[A-Za-z0-9_-]{2,}", query)]
    hits: list[SearchHit] = []

    for item in root.findall(".//item"):
        title = re.sub(r"\s+", " ", (item.findtext("title") or "")).strip()
        link = (item.findtext("link") or "").strip()
        desc = re.sub(r"<[^>]+>", " ", (item.findtext("description") or ""))
        desc = re.sub(r"\s+", " ", desc).strip()
        pub = (item.findtext("pubDate") or "")[:16]
        haystack = f"{title} {desc}".lower()
        if terms and not any(t in haystack for t in terms):
            continue
        if title and link:
            hits.append(SearchHit(source="rss", title=title, url=link, published=pub, summary=desc[:220]))
            if len(hits) >= limit:
                return hits

    if not hits:
        for entry in root.findall("atom:entry", ATOM_NS):
            title = re.sub(r"\s+", " ", (entry.findtext("atom:title", "", ATOM_NS) or "")).strip()
            link_el = entry.find("atom:link", ATOM_NS)
            link = (link_el.attrib.get("href", "") if link_el is not None else "").strip()
            summary = re.sub(r"<[^>]+>", " ", (entry.findtext("atom:summary", "", ATOM_NS) or ""))
            summary = re.sub(r"\s+", " ", summary).strip()
            pub = (entry.findtext("atom:updated", "", ATOM_NS) or entry.findtext("atom:published", "", ATOM_NS) or "")[:10]
            haystack = f"{title} {summary}".lower()
            if terms and not any(t in haystack for t in terms):
                continue
            if title and link:
                hits.append(SearchHit(source="rss", title=title, url=link, published=pub, summary=summary[:220]))
                if len(hits) >= limit:
                    return hits

    return hits


def load_sources_md(vault_path: str | Path | None = None) -> tuple[list[str], list[str]]:
    """Parse sources.md for (trusted_domains, rss_feeds)."""
    domains: list[str] = []
    feeds: list[str] = []
    if not vault_path:
        return domains, list(DEFAULT_RSS_FEEDS)

    candidate = Path(vault_path).expanduser().resolve() / "sources.md"
    if not candidate.exists():
        return domains, list(DEFAULT_RSS_FEEDS)

    section = ""
    for raw in candidate.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if line.startswith("#"):
            low = line.lower()
            if "rss" in low or "feed" in low:
                section = "rss"
            elif "domain" in low or "allow" in low or "trusted" in low:
                section = "domains"
            else:
                section = ""
            continue
        if not line.startswith(("-", "*")):
            continue
        item = line.lstrip("-* ").strip()
        url_m = re.search(r"https?://[^\s\)]+", item)
        if section == "rss" and url_m:
            feeds.append(url_m.group(0))
        elif section == "domains":
            dom = re.sub(r"^https?://", "", item.split()[0]).strip(chr(96) + "/")
            if "." in dom:
                domains.append(dom.lower())

    return domains, (feeds or list(DEFAULT_RSS_FEEDS))


def search_rss(query: str, feeds: list[str] | None = None, limit: int = 5, timeout: int = 10) -> list[SearchHit]:
    results: list[SearchHit] = []
    for feed_url in (feeds or DEFAULT_RSS_FEEDS):
        try:
            xml_text = _http_get_text(feed_url, timeout=timeout, accept="application/rss+xml, application/atom+xml, text/xml")
            results.extend(parse_rss_or_atom(xml_text, query=query, limit=max(1, limit - len(results))))
            if len(results) >= limit:
                break
        except Exception:
            continue
    return results[:limit]


def search_all(
    query: str,
    source: str = "all",
    limit: int = 5,
    vault_path: str | Path | None = None,
) -> tuple[list[SearchHit], list[str]]:
    """Query selected $0 open-web sources. Returns (hits, warnings)."""
    selected = ["arxiv", "github", "hn", "rss"] if source == "all" else [source]
    hits: list[SearchHit] = []
    warnings: list[str] = []
    _, feeds = load_sources_md(vault_path)

    for src in selected:
        try:
            if src == "arxiv":
                hits.extend(search_arxiv(query, limit=limit))
            elif src == "github":
                hits.extend(search_github(query, limit=limit))
            elif src == "hn":
                hits.extend(search_hn(query, limit=limit))
            elif src == "rss":
                hits.extend(search_rss(query, feeds=feeds, limit=limit))
        except Exception as exc:
            warnings.append(f"{src}: {exc}")

    return hits, warnings
