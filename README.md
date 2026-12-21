<p align="center">
  <img src="assets/banner.png" alt="claude-fang — $0 Live Web Engine for Claude Code's Second Brain" width="100%" />
</p>

<p align="center">
  <strong>Give Claude Code's Second Brain teeth.</strong><br />
  $0 live web search, low-token highlight fetch, and nightly stale-claim audits for local Markdown &amp; Obsidian vaults — <strong>zero paid search APIs</strong>.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.10%2B-E86A33?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/dependencies-0%20external-22C55E?style=flat-square" alt="Zero Dependencies" />
  <img src="https://img.shields.io/badge/API%20keys-%240%20none%20required-FFB067?style=flat-square" alt="Zero API Keys" />
  <img src="https://img.shields.io/badge/license-MIT-9CA3AF?style=flat-square" alt="MIT License" />
</p>

---

> **Built for Claude Code + Claude Opus 5.6** (`claude-opus-5-6`, GA Dec 21, 2026). Opus 5.6 can run hours-long jobs like auditing a large codebase with little steering, so pair it with `claude-fang audit --live` to let it sweep your whole vault overnight.

## Why `claude-fang`?

Local Obsidian vaults and Karpathy-style LLM Wikis have one blind spot: **the live web moves while your Markdown sits still**. Library APIs deprecate, docs 404, papers get updated, and 2023 benchmarks quietly rot inside your notes.

Most fixes wire up a paid search API key. **`claude-fang` fixes the same blind spot for $0** using pure Python stdlib and open, keyless primary-source endpoints:

- **Direct Web Fetch + Highlight Extraction** — strips `<nav>`, `<script>`, boilerplate, and cookie banners to return only high-density factual sentences (**99.8% measured token reduction** on `modelcontextprotocol.io/introduction`: ~41,555 raw tokens → ~103 highlight tokens).
- **4 Keyless Open APIs** — queries **arXiv Atom API**, **GitHub REST Search API**, **Hacker News Algolia API**, and your own **RSS/Atom feeds** in `sources.md`.
- **Automated Vault Audits** — flags every claim, URL, GitHub `owner/repo`, and `arXiv:` citation as `VERIFIED`, `STALE`, `BROKEN`, or `UNCHECKED`, and writes a Markdown report to `raw/`.
- **Native Claude Code Integration** — ships a ready-to-drop `.claude/skills/claude-fang/SKILL.md`, `CLAUDE.md` hygiene rules, and `cron` / macOS `launchd` generators for 3:00 AM nightly runs.

---

## Architecture

<p align="center">
  <img src="assets/architecture.png" alt="claude-fang 4-stage pipeline" width="100%" />
</p>

---

## Quickstart

```bash
git clone https://github.com/Gipppp121/claude-fang.git
cd claude-fang
pip install -e .
```

*(Zero external dependencies — you can also run it directly without installing via `python3 -m claude_fang.cli`.)*

### 1. Initialize your Obsidian / Markdown vault
```bash
claude-fang init /path/to/your-vault --append-claude-md
```
Creates `sources.md`, `raw/`, `.claude/skills/claude-fang/SKILL.md`, and appends web-hygiene rules to `CLAUDE.md`.

### 2. Scan for dated claims, repos, papers & links
```bash
claude-fang scan examples/demo-vault
```

### 3. Search $0 open APIs (no API keys)
```bash
claude-fang search "model context protocol" --source github --limit 3
claude-fang search "obsidian second brain" --source hn --limit 3
claude-fang search "autonomous agents" --source all --limit 2
```

### 4. Fetch concise low-token highlights
```bash
claude-fang fetch https://modelcontextprotocol.io/introduction --highlights 3
```

### 5. Run a live vault audit & schedule nightly runs
```bash
claude-fang audit examples/demo-vault --live --out raw/audit-latest.md

# Print a 3:00 AM crontab line (or --format launchd for macOS)
claude-fang nightly /path/to/your-vault --hour 3 --format cron
claude-fang nightly /path/to/your-vault --hour 3 --format launchd
```

---

## Live Terminal Demo

<p align="center">
  <img src="assets/terminal-demo.png" alt="claude-fang real CLI output on examples/demo-vault" width="100%" />
</p>

---

## Claude Code Skill Install

Running `claude-fang init <vault>` automatically installs `.claude/skills/claude-fang/SKILL.md` inside your vault. You can also copy it globally into Claude Code:

```bash
mkdir -p ~/.claude/skills/claude-fang
cp .claude/skills/claude-fang/SKILL.md ~/.claude/skills/claude-fang/SKILL.md
```

Once installed, Claude Code knows to run `claude-fang scan`, `claude-fang search`, `claude-fang fetch`, and `claude-fang audit --live` before trusting dated claims or pasting raw web pages into context.

---

## Tests

Run the full offline unit test suite:

```bash
python3 -m unittest discover -s tests -v
```

All 5 test suites cover HTML boilerplate stripping & token-reduction math, arXiv/GitHub/HN/RSS parsers, demo-vault scanning & auditing, `init` scaffolding + `sources.md` parsing, and `cron` / `launchd` schedule generation.

---

## Project Layout

```text
claude-fang/
├── claude_fang/
│   ├── cli.py          # Subcommands: init, scan, fetch, search, audit, nightly
│   ├── scanner.py      # Markdown/Obsidian claim, URL, GitHub & arXiv extractor
│   ├── fetcher.py      # Boilerplate stripper & low-token highlight scorer
│   ├── sources.py      # $0 connectors: arXiv, GitHub, HN Algolia, RSS/Atom
│   └── auditor.py      # VERIFIED / STALE / BROKEN audit engine & Markdown reporter
├── .claude/skills/claude-fang/SKILL.md
├── templates/
│   ├── CLAUDE_BLOCK.md
│   └── sources.md
├── examples/demo-vault/
├── tests/test_claude_fang.py
└── assets/
    ├── mascot.png / mascot.svg
    ├── banner.png
    ├── architecture.png
    └── terminal-demo.png
```

## License

[MIT](LICENSE)
