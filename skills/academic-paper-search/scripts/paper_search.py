#!/usr/bin/env python3
"""CLI wrapper for Academic Paper Search skill.

Searches Crossref, arXiv, and Europe PMC (plus optional Semantic Scholar)
using only the Python standard library and no API keys.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from search_engine import search_papers  # noqa: E402


def _format_markdown(res: dict, top: int) -> str:
    lines: list[str] = []
    lines.append(f"# Academic Paper Search Results (`{res.get('status', 'unknown')}`)")
    lines.append("")
    lines.append(f"- **Original query**: `{res.get('original_query', '')}`")
    if res.get("query_used") and res.get("query_used") != res.get("original_query"):
        lines.append(f"- **Query used**: `{res.get('query_used')}`")
    lines.append(f"- **Returned candidates (after deduplication/filter)**: {res.get('total', 0)}")

    providers = res.get("provider_results") or []
    if providers:
        prov_summary = ", ".join(
            f"{p.get('name', p.get('key', '?'))}: {p.get('status')} ({p.get('returned', 0)})"
            for p in providers
        )
        lines.append(f"- **Providers**: {prov_summary}")
    lines.append("")

    warnings = res.get("warnings") or []
    if warnings:
        lines.append("## Notes / Warnings")
        for w in warnings:
            lines.append(f"- {w}")
        lines.append("")

    papers = res.get("papers") or []
    shown = papers[:top] if top > 0 else papers
    if not shown:
        lines.append("No matching papers were returned.")
        return "\n".join(lines) + "\n"

    lines.append(f"## Papers (showing {len(shown)} of {len(papers)})")
    lines.append("")
    for idx, p in enumerate(shown, start=1):
        title = p.get("title") or "(Untitled)"
        year = p.get("year") or "n.d."
        authors = p.get("authors") or []
        author_str = ", ".join(authors[:5]) + (" et al." if len(authors) > 5 else "")
        venue = p.get("venue") or ""
        doi = p.get("doi") or ""
        url = p.get("url") or (f"https://doi.org/{doi}" if doi else "")
        oa = p.get("oa_status") or "unknown"
        cited = p.get("citation_count")
        sources = ", ".join(p.get("sources") or ([p.get("source")] if p.get("source") else []))

        lines.append(f"### {idx}. {title}")
        meta_parts = [f"**Year**: {year}"]
        if author_str:
            meta_parts.append(f"**Authors**: {author_str}")
        if venue:
            meta_parts.append(f"**Venue**: {venue}")
        if cited is not None:
            meta_parts.append(f"**Citations**: {cited}")
        meta_parts.append(f"**OA**: {oa}")
        if sources:
            meta_parts.append(f"**Sources**: {sources}")
        lines.append("- " + " | ".join(meta_parts))
        if doi:
            lines.append(f"- **DOI**: `{doi}`")
        if url:
            lines.append(f"- **URL**: {url}")
        if p.get("oa_url"):
            lines.append(f"- **OA Link**: {p['oa_url']}")
        abstract = (p.get("abstract") or "").strip()
        if abstract:
            snippet = abstract[:320] + ("..." if len(abstract) > 320 else "")
            lines.append(f"- **Abstract**: {snippet}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Search academic papers across Crossref, arXiv, and Europe PMC (no API keys required)."
    )
    parser.add_argument("query", help="Search keywords (English or Japanese).")
    parser.add_argument(
        "--providers",
        default="crossref,arxiv,europepmc",
        help="Comma-separated providers: crossref,arxiv,europepmc,semanticscholar (default: crossref,arxiv,europepmc).",
    )
    parser.add_argument("--limit", type=int, default=10, help="Candidates per provider (1-100, default: 10).")
    parser.add_argument("--top", type=int, default=15, help="Max results to show in markdown output (0 = all, default: 15).")
    parser.add_argument("--year-from", type=int, default=None, help="Minimum publication year.")
    parser.add_argument("--year-to", type=int, default=None, help="Maximum publication year.")
    parser.add_argument("--author", default="", help="Author name filter.")
    parser.add_argument("--oa-only", action="store_true", help="Only return papers with explicit open-access links.")
    parser.add_argument(
        "--sort",
        choices=("relevance", "newest", "oldest", "cited"),
        default="relevance",
        help="Sort order (default: relevance).",
    )
    parser.add_argument("--english-query", default="", help="Optional explicit English query override.")
    parser.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format (default: markdown).",
    )
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    providers = [p.strip() for p in args.providers.split(",") if p.strip()]
    res = search_papers(
        query=args.query,
        limit=args.limit,
        year_from=args.year_from,
        year_to=args.year_to,
        author=args.author,
        oa_only=args.oa_only,
        sort=args.sort,
        providers=providers,
        english_query=args.english_query,
    )

    if args.format == "json":
        if args.top > 0 and isinstance(res.get("papers"), list):
            res = dict(res, papers=res["papers"][: args.top])
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(_format_markdown(res, top=args.top))

    return 0 if res.get("status") in ("ok", "partial") else 1


if __name__ == "__main__":
    raise SystemExit(main())
