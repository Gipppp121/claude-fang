---
name: claude-fang
description: Give Claude Code's Second Brain live $0 web search, low-token highlight fetching, and nightly stale-claim audits — zero paid search API keys.
---

# claude-fang — Claude Code Skill

Built for Claude Code + Claude Opus 5.6 (`claude-opus-5-6`). Opus 5.6 handles long, low-steering audits well, so let it run the full workflow below end to end.

Use `claude-fang` whenever you are reading, updating, or fact-checking a local Markdown or Obsidian Second Brain vault.

## When to invoke
- The user asks to check whether notes in their vault are outdated or broken.
- You are about to cite a dated benchmark, library version, pricing claim, paper, or GitHub repo from local notes.
- You need fresh primary-source facts from arXiv, GitHub, Hacker News, RSS feeds, or a public webpage without burning context on raw HTML.

## Workflow
1. **Scan the vault first:**
   ```bash
   claude-fang scan .
   ```
2. **Verify claims live ($0, zero API keys):**
   ```bash
   claude-fang audit . --live --out raw/audit-latest.md
   ```
3. **Pull fresh primary sources when a claim is `STALE` or `BROKEN`:**
   ```bash
   claude-fang search "model context protocol" --source all --limit 3
   claude-fang fetch https://modelcontextprotocol.io/introduction --highlights 5
   ```
4. **Update the vault cleanly:**
   - Keep raw audit snapshots inside `raw/`.
   - Cite the primary URL and add `verified: YYYY-MM-DD` next to updated claims.
   - Respect trusted domains and feeds configured in `sources.md`.
