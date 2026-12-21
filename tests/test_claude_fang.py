"""Unit tests for claude-fang (100% deterministic & offline-safe)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from claude_fang.auditor import audit_vault, render_markdown_report
from claude_fang.cli import generate_nightly_config, main
from claude_fang.fetcher import extract_highlights
from claude_fang.scanner import scan_vault
from claude_fang.sources import (
    load_sources_md,
    parse_arxiv_atom,
    parse_github_search,
    parse_hn_algolia,
    parse_rss_or_atom,
)

SAMPLE_HTML = """<!doctype html>
<html>
<head>
  <title>MCP Specification Overview</title>
  <meta name="description" content="Model Context Protocol connects AI agents to tools." />
  <style>body { color: #fff; }</style>
</head>
<body>
  <nav>Home Docs Sign In Cookie Policy</nav>
  <main>
    <article>
      <h1>Model Context Protocol</h1>
      <p>The Model Context Protocol (MCP) standardizes JSON-RPC tool calling between Claude agents and local servers in 2025.</p>
      <p>Benchmarks show structured highlight extraction reduces raw HTML token usage by 92% on documentation pages.</p>
      <p>Developers can ship zero-dependency CLI tools that verify Markdown vaults against arXiv and GitHub APIs.</p>
      <p>Please accept our cookie policy and sign in to subscribe to our newsletter.</p>
    </article>
  </main>
  <footer>All rights reserved 2026</footer>
  <script>console.log("ignore me");</script>
</body>
</html>
"""

SAMPLE_ARXIV_ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/2308.11432v1</id>
    <published>2023-08-22T17:59:01Z</published>
    <title>A Survey on Large Language Model based Autonomous Agents</title>
    <summary>Autonomous agents powered by LLMs plan, remember, and use external tools.</summary>
    <author><name>Lei Wang</name></author>
    <author><name>Chen Ma</name></author>
  </entry>
</feed>
"""

SAMPLE_GITHUB_JSON = json.dumps(
    {
        "items": [
            {
                "full_name": "modelcontextprotocol/servers",
                "html_url": "https://github.com/modelcontextprotocol/servers",
                "description": "Model Context Protocol Servers",
                "stargazers_count": 42000,
                "pushed_at": "2026-12-20T10:00:00Z",
                "language": "TypeScript",
            }
        ]
    }
)

SAMPLE_HN_JSON = json.dumps(
    {
        "hits": [
            {
                "objectID": "43000001",
                "title": "Karpathy on LLM Wikis and Personal Knowledge Bases",
                "url": "https://simonwillison.net/",
                "points": 512,
                "num_comments": 184,
                "created_at": "2026-11-15T12:00:00Z",
            }
        ]
    }
)

SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <title>Test Feed</title>
  <item>
    <title>Building a local Claude Code Second Brain</title>
    <link>https://example.com/claude-second-brain</link>
    <description>How to keep Obsidian notes fresh using open web APIs.</description>
    <pubDate>Mon, 21 Dec 2026</pubDate>
  </item>
  <item>
    <title>Unrelated gardening tips</title>
    <link>https://example.com/garden</link>
    <description>Water tomatoes daily.</description>
    <pubDate>Mon, 21 Dec 2026</pubDate>
  </item>
</channel></rss>
"""


class TestClaudeFang(unittest.TestCase):
    def test_extract_highlights_strips_boilerplate(self) -> None:
        title, desc, hl, raw_tok, hl_tok, pct = extract_highlights(SAMPLE_HTML, max_highlights=3)
        self.assertEqual(title, "MCP Specification Overview")
        self.assertIn("Model Context Protocol", desc)
        self.assertGreaterEqual(len(hl), 2)
        joined = " ".join(hl).lower()
        self.assertNotIn("cookie policy", joined)
        self.assertNotIn("ignore me", joined)
        self.assertLess(hl_tok, raw_tok)
        self.assertGreater(pct, 0.0)

    def test_open_source_parsers(self) -> None:
        ax = parse_arxiv_atom(SAMPLE_ARXIV_ATOM)
        self.assertEqual(len(ax), 1)
        self.assertEqual(ax[0].source, "arxiv")
        self.assertIn("Autonomous Agents", ax[0].title)

        gh = parse_github_search(SAMPLE_GITHUB_JSON)
        self.assertEqual(len(gh), 1)
        self.assertEqual(gh[0].title, "modelcontextprotocol/servers")
        self.assertIn("42,000", gh[0].meta)

        hn = parse_hn_algolia(SAMPLE_HN_JSON)
        self.assertEqual(len(hn), 1)
        self.assertIn("512 pts", hn[0].meta)

        rss = parse_rss_or_atom(SAMPLE_RSS, query="claude obsidian", limit=5)
        self.assertEqual(len(rss), 1)
        self.assertIn("Second Brain", rss[0].title)

    def test_scan_and_offline_audit_demo_vault(self) -> None:
        demo = Path(__file__).resolve().parent.parent / "examples" / "demo-vault"
        scan = scan_vault(demo)
        self.assertEqual(scan.total_notes, 3)
        self.assertGreaterEqual(scan.total_repos, 2)
        self.assertGreaterEqual(scan.total_arxiv, 2)
        self.assertGreaterEqual(scan.total_claims, 4)

        report = audit_vault(demo, live=False, stale_year_cutoff=2025)
        self.assertGreaterEqual(report.count("STALE"), 3)
        self.assertGreaterEqual(report.count("UNCHECKED"), 4)
        md = render_markdown_report(report)
        self.assertIn("# claude-fang Vault Audit", md)
        self.assertIn("STALE", md)

    def test_init_and_sources_md(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rc = main(["init", tmp, "--append-claude-md"])
            self.assertEqual(rc, 0)
            root = Path(tmp)
            self.assertTrue((root / "sources.md").exists())
            self.assertTrue((root / "raw").is_dir())
            self.assertTrue((root / ".claude" / "skills" / "claude-fang" / "SKILL.md").exists())
            self.assertTrue((root / "CLAUDE.md").exists())
            domains, feeds = load_sources_md(root)
            self.assertIn("arxiv.org", domains)
            self.assertGreaterEqual(len(feeds), 3)

    def test_nightly_generators(self) -> None:
        cron = generate_nightly_config("/tmp/my-vault", hour=3, fmt="cron")
        self.assertIn("0 3 * * *", cron)
        self.assertIn("--live", cron)

        plist = generate_nightly_config("/tmp/my-vault", hour=4, fmt="launchd")
        self.assertIn("<integer>4</integer>", plist)
        self.assertIn("com.claude-fang.nightly-audit", plist)


if __name__ == "__main__":
    unittest.main()
