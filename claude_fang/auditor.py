"""Vault auditor: flags VERIFIED, STALE, BROKEN, and UNCHECKED claims/links/repos/papers."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from claude_fang.fetcher import check_url_status
from claude_fang.scanner import VaultScan, scan_vault
from claude_fang.sources import fetch_arxiv_by_id, fetch_github_repo


@dataclass
class AuditFinding:
    status: str  # VERIFIED | STALE | BROKEN | UNCHECKED
    kind: str    # claim | url | github | arxiv | note
    file: str
    target: str
    detail: str


@dataclass
class AuditReport:
    vault: str
    generated_at: str
    live: bool
    scan: VaultScan
    findings: list[AuditFinding] = field(default_factory=list)

    def count(self, status: str) -> int:
        return sum(1 for f in self.findings if f.status == status)


def audit_vault(
    vault_path: str | Path,
    live: bool = False,
    stale_year_cutoff: int | None = None,
) -> AuditReport:
    now = datetime.now(timezone.utc)
    cutoff_year = stale_year_cutoff or (now.year - 1)
    scan = scan_vault(vault_path)
    findings: list[AuditFinding] = []

    for note in scan.notes:
        for claim in note.claims:
            oldest = claim.oldest_year
            if oldest is not None and oldest < cutoff_year:
                findings.append(
                    AuditFinding(
                        status="STALE",
                        kind="claim",
                        file=f"{note.path}:{claim.line}",
                        target=f"year {oldest}",
                        detail=claim.text,
                    )
                )
            elif claim.volatile_terms:
                findings.append(
                    AuditFinding(
                        status="STALE" if note.days_old >= 60 else "UNCHECKED",
                        kind="claim",
                        file=f"{note.path}:{claim.line}",
                        target=", ".join(claim.volatile_terms[:3]),
                        detail=claim.text,
                    )
                )

        for repo in note.github_repos:
            if not live:
                findings.append(
                    AuditFinding(
                        status="UNCHECKED",
                        kind="github",
                        file=note.path,
                        target=repo,
                        detail="Pass --live to verify GitHub repo activity & archive state",
                    )
                )
                continue
            try:
                data = fetch_github_repo(repo)
                stars = data.get("stargazers_count", 0)
                pushed = (data.get("pushed_at") or "")[:10]
                archived = bool(data.get("archived", False))
                if archived:
                    findings.append(
                        AuditFinding(
                            status="STALE",
                            kind="github",
                            file=note.path,
                            target=repo,
                            detail=f"Archived repo (★ {stars:,}, last push {pushed})",
                        )
                    )
                else:
                    findings.append(
                        AuditFinding(
                            status="VERIFIED",
                            kind="github",
                            file=note.path,
                            target=repo,
                            detail=f"Active (★ {stars:,}, last push {pushed})",
                        )
                    )
            except Exception as exc:
                findings.append(
                    AuditFinding(
                        status="BROKEN",
                        kind="github",
                        file=note.path,
                        target=repo,
                        detail=f"GitHub lookup failed: {str(exc)[:70]}",
                    )
                )

        for aid in note.arxiv_ids:
            if not live:
                findings.append(
                    AuditFinding(
                        status="UNCHECKED",
                        kind="arxiv",
                        file=note.path,
                        target=f"arXiv:{aid}",
                        detail="Pass --live to verify paper metadata via arXiv Atom API",
                    )
                )
                continue
            try:
                hit = fetch_arxiv_by_id(aid)
                if hit:
                    findings.append(
                        AuditFinding(
                            status="VERIFIED",
                            kind="arxiv",
                            file=note.path,
                            target=f"arXiv:{aid}",
                            detail=f"{hit.title[:70]} ({hit.published})",
                        )
                    )
                else:
                    findings.append(
                        AuditFinding(
                            status="BROKEN",
                            kind="arxiv",
                            file=note.path,
                            target=f"arXiv:{aid}",
                            detail="Paper not found on arXiv",
                        )
                    )
            except Exception as exc:
                findings.append(
                    AuditFinding(
                        status="BROKEN",
                        kind="arxiv",
                        file=note.path,
                        target=f"arXiv:{aid}",
                        detail=f"arXiv lookup failed: {str(exc)[:70]}",
                    )
                )

        for url in note.urls:
            if "github.com/" in url or "arxiv.org/" in url:
                continue
            if not live:
                findings.append(
                    AuditFinding(
                        status="UNCHECKED",
                        kind="url",
                        file=note.path,
                        target=url,
                        detail="Pass --live to run HTTP link check",
                    )
                )
                continue
            code, note_msg = check_url_status(url)
            if 200 <= code < 400:
                findings.append(
                    AuditFinding(
                        status="VERIFIED",
                        kind="url",
                        file=note.path,
                        target=url,
                        detail=f"HTTP {code}",
                    )
                )
            else:
                findings.append(
                    AuditFinding(
                        status="BROKEN",
                        kind="url",
                        file=note.path,
                        target=url,
                        detail=note_msg,
                    )
                )

    return AuditReport(
        vault=str(Path(vault_path).expanduser().resolve()),
        generated_at=now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        live=live,
        scan=scan,
        findings=findings,
    )


def render_markdown_report(report: AuditReport) -> str:
    bt = chr(96)
    lines = [
        f"# claude-fang Vault Audit — {report.generated_at[:10]}",
        "",
        f"- **Vault:** {bt}{report.vault}{bt}",
        f"- **Mode:** {'LIVE ($0 open-web verification)' if report.live else 'OFFLINE (static scan)'}",
        f"- **Notes scanned:** {report.scan.total_notes}",
        f"- **Summary:** "
        f"{bt}{report.count('VERIFIED')} VERIFIED{bt} · "
        f"{bt}{report.count('STALE')} STALE{bt} · "
        f"{bt}{report.count('BROKEN')} BROKEN{bt} · "
        f"{bt}{report.count('UNCHECKED')} UNCHECKED{bt}",
        "",
        "| Status | Kind | Location | Target | Detail |",
        "| --- | --- | --- | --- | --- |",
    ]
    for f in report.findings:
        safe_detail = f.detail.replace("|", "\\|")
        safe_target = f.target.replace("|", "\\|")
        lines.append(f"| **{f.status}** | {f.kind} | {bt}{f.file}{bt} | {safe_target} | {safe_detail} |")
    lines.append("")
    return "\n".join(lines)
