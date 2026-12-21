"""Scan a local Markdown / Obsidian vault for dated claims, URLs, GitHub repos, and arXiv IDs."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

SKIP_DIRS = {".git", ".obsidian", ".trash", "node_modules", "__pycache__", ".venv", "venv", "raw"}

URL_RE = re.compile(r"https?://[^\s\)\]>\x22\x27\x60]+")
GITHUB_URL_RE = re.compile(r"https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)")
ARXIV_RE = re.compile(r"(?:arxiv\.org/(?:abs|pdf)/|arXiv:)(\d{4}\.\d{4,5}(?:v\d+)?)", re.IGNORECASE)
YEAR_RE = re.compile(r"\b(202[0-9])\b")
ISO_DATE_RE = re.compile(r"\b(202\d-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01]))\b")
VOLATILE_RE = re.compile(
    r"\b(latest|currently|as of|pricing|per million|released|benchmark|v\d+\.\d+|deprecated|default)\b",
    re.IGNORECASE,
)


@dataclass
class ClaimRef:
    file: str
    line: int
    text: str
    years: list[int] = field(default_factory=list)
    iso_dates: list[str] = field(default_factory=list)
    volatile_terms: list[str] = field(default_factory=list)

    @property
    def oldest_year(self) -> int | None:
        return min(self.years) if self.years else None


@dataclass
class NoteScan:
    path: str
    days_old: int
    modified_iso: str
    urls: list[str] = field(default_factory=list)
    github_repos: list[str] = field(default_factory=list)
    arxiv_ids: list[str] = field(default_factory=list)
    claims: list[ClaimRef] = field(default_factory=list)

    @property
    def staleness(self) -> str:
        if self.days_old >= 180:
            return "STALE"
        if self.days_old >= 60:
            return "AGING"
        return "FRESH"


@dataclass
class VaultScan:
    vault: str
    scanned_at: str
    notes: list[NoteScan] = field(default_factory=list)

    @property
    def total_notes(self) -> int:
        return len(self.notes)

    @property
    def total_urls(self) -> int:
        return sum(len(n.urls) for n in self.notes)

    @property
    def total_repos(self) -> int:
        return len({r for n in self.notes for r in n.github_repos})

    @property
    def total_arxiv(self) -> int:
        return len({a for n in self.notes for a in n.arxiv_ids})

    @property
    def total_claims(self) -> int:
        return sum(len(n.claims) for n in self.notes)


def _clean_url(raw: str) -> str:
    return raw.rstrip(".,;:!?")


def _clean_repo(raw: str) -> str:
    owner, repo = raw.split("/", 1)
    repo = repo.removesuffix(".git").rstrip(".,;:!?")
    return f"{owner}/{repo}"


def scan_markdown_file(file_path: Path, vault_root: Path, now: datetime | None = None) -> NoteScan:
    now = now or datetime.now(timezone.utc)
    stat = file_path.stat()
    mtime = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
    days_old = max(0, (now - mtime).days)
    rel = str(file_path.relative_to(vault_root))

    text = file_path.read_text(encoding="utf-8", errors="replace")
    urls: list[str] = []
    seen_urls: set[str] = set()
    repos: list[str] = []
    seen_repos: set[str] = set()
    arxiv_ids: list[str] = []
    seen_arxiv: set[str] = set()
    claims: list[ClaimRef] = []

    in_code_fence = False
    for idx, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if stripped.startswith(chr(96) * 3):
            in_code_fence = not in_code_fence
            continue
        if in_code_fence or not stripped:
            continue

        for match in URL_RE.findall(stripped):
            u = _clean_url(match)
            if u not in seen_urls and not u.startswith(("http://localhost", "http://127.0.0.1")):
                seen_urls.add(u)
                urls.append(u)

        for match in GITHUB_URL_RE.findall(stripped):
            repo = _clean_repo(match)
            if repo.lower() not in seen_repos:
                seen_repos.add(repo.lower())
                repos.append(repo)

        for match in ARXIV_RE.findall(stripped):
            aid = match.rstrip(".")
            if aid not in seen_arxiv:
                seen_arxiv.add(aid)
                arxiv_ids.append(aid)

        if stripped.startswith("#") or stripped == "---":
            continue

        years = [int(y) for y in YEAR_RE.findall(stripped)]
        iso_dates = ISO_DATE_RE.findall(stripped)
        volatile = sorted({m.lower() for m in VOLATILE_RE.findall(stripped)})

        if years or iso_dates or volatile:
            claims.append(
                ClaimRef(
                    file=rel,
                    line=idx,
                    text=stripped[:180],
                    years=years,
                    iso_dates=iso_dates,
                    volatile_terms=volatile,
                )
            )

    return NoteScan(
        path=rel,
        days_old=days_old,
        modified_iso=mtime.strftime("%Y-%m-%d"),
        urls=urls,
        github_repos=repos,
        arxiv_ids=arxiv_ids,
        claims=claims,
    )


def scan_vault(vault_path: str | Path, include_raw: bool = False) -> VaultScan:
    root = Path(vault_path).expanduser().resolve()
    if not root.exists():
        raise FileNotFoundError(f"Vault path does not exist: {root}")

    now = datetime.now(timezone.utc)
    skip = set(SKIP_DIRS)
    if include_raw:
        skip.discard("raw")

    notes: list[NoteScan] = []
    for path in sorted(root.rglob("*.md")):
        if any(part in skip for part in path.relative_to(root).parts[:-1]):
            continue
        if path.name.lower() in {"sources.md", "claude.md"}:
            continue
        notes.append(scan_markdown_file(path, root, now=now))

    return VaultScan(
        vault=str(root),
        scanned_at=now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        notes=notes,
    )
