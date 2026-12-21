"""Command-line interface for claude-fang."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from claude_fang import __version__
from claude_fang.auditor import audit_vault, render_markdown_report
from claude_fang.fetcher import fetch_url
from claude_fang.scanner import scan_vault
from claude_fang.sources import search_all

STATUS_BADGE = {
    "VERIFIED": "[VERIFIED ]",
    "STALE": "[STALE    ]",
    "BROKEN": "[BROKEN   ]",
    "UNCHECKED": "[UNCHECKED]",
}

DEFAULT_SOURCES_MD = """# Trusted Sources & Feeds (claude-fang)

## Trusted Domains
- docs.anthropic.com
- github.com
- arxiv.org
- modelcontextprotocol.io
- simonwillison.net
- karpathy.github.io

## RSS & Atom Feeds
- https://simonwillison.net/atom/everything/
- https://blog.langchain.dev/rss/
- https://huggingface.co/blog/feed.xml
"""

DEFAULT_CLAUDE_BLOCK = """## Second Brain Web Hygiene (claude-fang)
- Before citing any dated claim, version number, pricing, or repo status from this vault, run claude-fang scan . or claude-fang search "<topic>" ($0, zero API keys).
- Prefer claude-fang fetch <url> --highlights 5 over dumping raw HTML into context.
- Save nightly audit reports under raw/audit-YYYY-MM-DD.md and update stale notes only with verified primary sources from sources.md.
"""

DEFAULT_SKILL_MD = """---
name: claude-fang
description: Give Claude Code's Second Brain live $0 web search, low-token highlight fetching, and stale-claim audits without paid search API keys.
---

# claude-fang Skill

Use this skill whenever the user asks to verify facts in a local Markdown/Obsidian vault, find recent papers/repos/discussions, fetch concise web highlights, or run a vault staleness audit.

## Commands
- claude-fang scan <vault> — list dated claims, volatile statements, URLs, GitHub repos, and arXiv IDs.
- claude-fang search "<query>" --source all|arxiv|github|hn|rss --limit 5 — query $0 open APIs (no API keys).
- claude-fang fetch <url> --highlights 5 — strip boilerplate and return top factual highlights with token savings.
- claude-fang audit <vault> --live --out raw/audit-latest.md — verify links, GitHub repos, and arXiv papers, and flag stale claims.

## Operating Rules
1. Never invent citations or dates — always run claude-fang search or claude-fang fetch first.
2. Respect trusted domains and feeds in sources.md.
3. Put raw audit outputs in raw/ and keep synthesized wiki notes clean with explicit verified dates.
"""


def cmd_init(args: argparse.Namespace) -> int:
    vault = Path(args.vault).expanduser().resolve()
    vault.mkdir(parents=True, exist_ok=True)
    raw_dir = vault / "raw"
    raw_dir.mkdir(exist_ok=True)

    sources_file = vault / "sources.md"
    if not sources_file.exists() or args.force:
        sources_file.write_text(DEFAULT_SOURCES_MD, encoding="utf-8")
        print(f"created  {sources_file}")
    else:
        print(f"exists   {sources_file}")

    skill_dir = vault / ".claude" / "skills" / "claude-fang"
    skill_dir.mkdir(parents=True, exist_ok=True)
    skill_file = skill_dir / "SKILL.md"
    if not skill_file.exists() or args.force:
        skill_file.write_text(DEFAULT_SKILL_MD, encoding="utf-8")
        print(f"created  {skill_file}")
    else:
        print(f"exists   {skill_file}")

    if args.append_claude_md:
        claude_md = vault / "CLAUDE.md"
        existing = claude_md.read_text(encoding="utf-8") if claude_md.exists() else ""
        if "claude-fang" not in existing:
            sep = "\n\n" if existing and not existing.endswith("\n\n") else ""
            claude_md.write_text(existing + sep + DEFAULT_CLAUDE_BLOCK, encoding="utf-8")
            print(f"updated  {claude_md}")
        else:
            print(f"exists   {claude_md} (already references claude-fang)")
    else:
        print("\nAdd this block to your CLAUDE.md (or re-run with --append-claude-md):\n")
        print(DEFAULT_CLAUDE_BLOCK.strip())
    return 0


def cmd_scan(args: argparse.Namespace) -> int:
    scan = scan_vault(args.vault)
    print(f"claude-fang scan · {scan.vault}")
    print(
        f"notes: {scan.total_notes} | claims: {scan.total_claims} | "
        f"urls: {scan.total_urls} | repos: {scan.total_repos} | arxiv: {scan.total_arxiv}"
    )
    print("-" * 78)
    for note in scan.notes:
        print(
            f"[{note.staleness:5}] {note.path:<28} "
            f"claims={len(note.claims):<2} urls={len(note.urls):<2} "
            f"repos={len(note.github_repos):<2} arxiv={len(note.arxiv_ids):<2} (mod {note.modified_iso})"
        )
        for c in note.claims[:3]:
            tag = f"yr={c.oldest_year}" if c.oldest_year else ",".join(c.volatile_terms[:2])
            print(f"        L{c.line:<3} ({tag}) {c.text[:74]}")
    return 0


def cmd_fetch(args: argparse.Namespace) -> int:
    res = fetch_url(args.url, max_highlights=args.highlights)
    print(f"URL:        {res.url}")
    print(f"Title:      {res.title}")
    print(
        f"Tokens:     ~{res.raw_tokens_est:,} raw -> ~{res.highlight_tokens_est:,} highlights "
        f"({res.reduction_pct}% reduction)"
    )
    if res.description:
        print(f"Summary:    {res.description[:180]}")
    print("\nHighlights:")
    for idx, h in enumerate(res.highlights, start=1):
        print(f"  {idx}. {h}")
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    hits, warnings = search_all(
        args.query,
        source=args.source,
        limit=args.limit,
        vault_path=args.vault,
    )
    print(f"claude-fang search · query={args.query!r} · source={args.source} · $0 open APIs")
    print("-" * 78)
    for h in hits:
        meta = f" · {h.meta}" if h.meta else ""
        print(f"[{h.source.upper():6}] {h.title} ({h.published}{meta})")
        print(f"         {h.url}")
        if h.summary:
            print(f"         {h.summary[:120]}")
    if not hits:
        print("No hits returned.")
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    report = audit_vault(args.vault, live=args.live)
    mode = "LIVE" if report.live else "OFFLINE"
    print(f"claude-fang audit ({mode}) · {report.vault}")
    print(
        f"VERIFIED: {report.count('VERIFIED')} | "
        f"STALE: {report.count('STALE')} | "
        f"BROKEN: {report.count('BROKEN')} | "
        f"UNCHECKED: {report.count('UNCHECKED')}"
    )
    print("-" * 88)
    for f in report.findings:
        badge = STATUS_BADGE.get(f.status, f"[{f.status}]")
        print(f"{badge} {f.kind:<6} {f.file:<26} {f.target:<28} {f.detail[:44]}")

    if args.out:
        out_path = Path(args.out).expanduser()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(render_markdown_report(report), encoding="utf-8")
        print(f"\nReport written -> {out_path}")
    return 0


def generate_nightly_config(vault: str | Path, hour: int = 3, fmt: str = "cron") -> str:
    vault_abs = str(Path(vault).expanduser().resolve())
    exe = shutil.which("claude-fang") or "claude-fang"
    out_file = f"{vault_abs}/raw/audit-$(date +\\%Y-\\%m-\\%d).md"
    if fmt == "cron":
        return (
            f"# claude-fang nightly Second Brain audit ({hour:02d}:00 daily)\n"
            f"0 {hour} * * * {exe} audit {vault_abs!r} --live --out \"{out_file}\" >> \"{vault_abs}/raw/nightly.log\" 2>&1\n"
        )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.claude-fang.nightly-audit</string>
  <key>ProgramArguments</key>
  <array>
    <string>{exe}</string>
    <string>audit</string>
    <string>{vault_abs}</string>
    <string>--live</string>
    <string>--out</string>
    <string>{vault_abs}/raw/audit-latest.md</string>
  </array>
  <key>StartCalendarInterval</key>
  <dict>
    <key>Hour</key>
    <integer>{hour}</integer>
    <key>Minute</key>
    <integer>0</integer>
  </dict>
  <key>StandardOutPath</key>
  <string>{vault_abs}/raw/nightly.log</string>
  <key>StandardErrorPath</key>
  <string>{vault_abs}/raw/nightly.err.log</string>
</dict>
</plist>
"""


def cmd_nightly(args: argparse.Namespace) -> int:
    cfg = generate_nightly_config(args.vault, hour=args.hour, fmt=args.format)
    if args.write:
        out = Path(args.write).expanduser()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(cfg, encoding="utf-8")
        print(f"Wrote {args.format} schedule -> {out}")
    else:
        print(cfg.rstrip())
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="claude-fang",
        description="Give Claude Code's Second Brain teeth — $0 live web search, highlight fetch, and nightly stale-claim audits.",
    )
    parser.add_argument("--version", action="version", version=f"claude-fang {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Scaffold sources.md, raw/, SKILL.md, and CLAUDE.md block in a vault")
    p_init.add_argument("vault", help="Path to your Obsidian / Markdown vault")
    p_init.add_argument("--append-claude-md", action="store_true", help="Append the claude-fang block to CLAUDE.md")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing template files")
    p_init.set_defaults(func=cmd_init)

    p_scan = sub.add_parser("scan", help="Scan a vault for dated claims, URLs, GitHub repos, and arXiv IDs")
    p_scan.add_argument("vault", help="Path to your Obsidian / Markdown vault")
    p_scan.set_defaults(func=cmd_scan)

    p_fetch = sub.add_parser("fetch", help="Fetch a webpage and extract concise low-token highlights")
    p_fetch.add_argument("url", help="Public HTTP(S) URL to fetch")
    p_fetch.add_argument("--highlights", type=int, default=5, help="Max highlights to extract (default: 5)")
    p_fetch.set_defaults(func=cmd_fetch)

    p_search = sub.add_parser("search", help="Search $0 open APIs (arXiv, GitHub, HN, RSS) with zero API keys")
    p_search.add_argument("query", help="Search query")
    p_search.add_argument("--source", choices=["all", "arxiv", "github", "hn", "rss"], default="all")
    p_search.add_argument("--limit", type=int, default=3, help="Max results per source (default: 3)")
    p_search.add_argument("--vault", default=None, help="Optional vault path to read sources.md feeds")
    p_search.set_defaults(func=cmd_search)

    p_audit = sub.add_parser("audit", help="Audit vault claims, links, repos, and arXiv papers")
    p_audit.add_argument("vault", help="Path to your Obsidian / Markdown vault")
    p_audit.add_argument("--live", action="store_true", help="Verify URLs, GitHub repos, and arXiv IDs live ($0)")
    p_audit.add_argument("--out", default=None, help="Write Markdown report to this path")
    p_audit.set_defaults(func=cmd_audit)

    p_nightly = sub.add_parser("nightly", help="Generate crontab or macOS launchd plist for nightly audits")
    p_nightly.add_argument("vault", help="Path to your Obsidian / Markdown vault")
    p_nightly.add_argument("--hour", type=int, default=3, help="Hour of day (0-23, default: 3)")
    p_nightly.add_argument("--format", choices=["cron", "launchd"], default="cron")
    p_nightly.add_argument("--write", default=None, help="Optional file path to write the config")
    p_nightly.set_defaults(func=cmd_nightly)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
