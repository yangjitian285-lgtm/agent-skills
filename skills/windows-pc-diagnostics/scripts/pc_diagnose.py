#!/usr/bin/env python3
"""CLI wrapper for Windows PC Diagnostics skill.

Runs read-only local Windows diagnostics via collector.py + engine/PC_Check.ps1
and formats the structured summary produced by pc_model.py.
Standard library only; no network access and no system modifications.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from collector import CollectRunner, CollectionError  # noqa: E402
from pc_model import build_model  # noqa: E402


def _format_markdown(model: dict, report_path: Path | None = None) -> str:
    lines: list[str] = []
    summary = model.get("summary", {})
    lines.append(f"# Windows PC Diagnostics ({summary.get('tone', 'unknown').upper()})")
    lines.append("")
    lines.append(f"- **Headline**: {summary.get('headline', '')}")
    lines.append(f"- **Summary**: {summary.get('body', '')}")
    lines.append(f"- **Measured at**: {summary.get('source_time', 'unknown')}")
    if report_path is not None:
        lines.append(f"- **Raw report**: `{report_path}`")
    lines.append("")

    actions = model.get("actions") or []
    if actions:
        lines.append("## Recommended Actions")
        for act in actions:
            lines.append(f"- **{act.get('title', '')}**: {act.get('body', '')}")
        lines.append("")

    lines.append("## Primary Indicators")
    for card in model.get("primary") or []:
        pct = f" ({card['percent']}%)" if card.get("percent") is not None else ""
        lines.append(f"- **{card.get('title', '')}** [{card.get('tone', '')}]: {card.get('short', '')}{pct} — {card.get('status', '')}")
        if card.get("detail"):
            lines.append(f"  - {card['detail']}")
    lines.append("")

    lines.append("## Detailed Sections")
    for sec in model.get("details") or []:
        lines.append(f"### {sec.get('title', '')} — {sec.get('status', '')}")
        if sec.get("explanation"):
            lines.append(f"{sec['explanation']}")
        for label, val in sec.get("values") or []:
            lines.append(f"- **{label}**: {val}")
        lines.append("")

    unknowns = model.get("unknowns") or []
    if unknowns:
        lines.append("## Unverified Sections")
        lines.append(", ".join(str(u) for u in unknowns))
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run read-only Windows PC health diagnostics and output a structured summary."
    )
    parser.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Output format (default: markdown).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Directory to store raw PC_Report.json (defaults to %%LOCALAPPDATA%%\\PC_Health_App\\reports).",
    )
    parser.add_argument(
        "--from-json",
        type=Path,
        default=None,
        help="Analyze an existing PC_Report.json file instead of running a new collection.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=300.0,
        help="Maximum seconds to wait for PowerShell diagnostics (default: 300).",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress progress lines on stderr.",
    )
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    report_path: Path | None = None
    if args.from_json is not None:
        report_path = args.from_json.resolve()
        try:
            report = json.loads(report_path.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            print(f"Error reading JSON report: {exc}", file=sys.stderr)
            return 2
    else:
        ps_script = SCRIPT_DIR / "engine" / "PC_Check.ps1"
        callback = None if args.quiet else (lambda msg: print(f"[progress] {msg}", file=sys.stderr, flush=True))
        runner = CollectRunner(
            script_path=ps_script,
            output_root=args.output_dir,
            callback=callback,
            timeout=args.timeout,
        )
        try:
            report, report_path = runner.run()
        except CollectionError as exc:
            print(f"Diagnostics failed: {exc}", file=sys.stderr)
            return 1

    model = build_model(report)
    if args.format == "json":
        payload = {
            "report_path": str(report_path) if report_path else None,
            "model": model,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(_format_markdown(model, report_path=report_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
