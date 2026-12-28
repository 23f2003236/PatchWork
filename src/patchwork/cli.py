"""Command-line interface for offline Python inspection."""

import argparse
import json
import sys
from pathlib import Path

from .inventory import InvalidRoot, Inventory, scan
from .ranking import Match, rank, tokens


def arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="patchwork", description="Inspect local Python code offline."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    inspect = commands.add_parser(
        "inspect",
        help="List Python files and explain lexical matches",
        allow_abbrev=False,
        description="Inspect a local Python project without importing or running its code.",
    )
    inspect.add_argument(
        "--repo", required=True, metavar="PATH", help="Readable project directory"
    )
    inspect.add_argument(
        "--query", metavar="TEXT", help="Rank by issue terms (default: inventory only)"
    )
    inspect.add_argument(
        "--top-k", type=int, default=10, metavar="N", help="Match limit, 1–100 (default: 10)"
    )
    inspect.add_argument("--json", action="store_true", help="Write a single JSON report")
    args = parser.parse_args(argv)
    if not args.repo:
        inspect.error("--repo requires a directory")
    if not 1 <= args.top_k <= 100:
        inspect.error("--top-k must be between 1 and 100")
    args.terms = tokens(args.query or "")
    if args.query is not None and not args.terms:
        inspect.error("--query needs at least one letter a-z or digit 0-9")
    return args


def display(path: str) -> str:
    return path if path.isprintable() else ascii(path)


def render_text(inventory: Inventory, matches: list[Match], queried: bool) -> str:
    files = inventory.files
    tests = sum(file["is_test"] for file in files)
    symbols = sum(len(file["symbols"]) for file in files)
    lines = [
        f"Python files: {len(files)} | Test files: {tests} | Symbols: {symbols} | Warnings: {len(inventory.warnings)}"
    ]
    if inventory.truncated:
        lines.append("Partial inventory: scan budget reached.")
    if queried:
        lines.append(f"Matches shown: {len(matches)}")
        for match in matches:
            lines.append(
                f"  {match['score']:>3}  {display(match['path'])}  ({', '.join(match['reasons'])})"
            )
    else:
        for file in files:
            label = " [test]" if file["is_test"] else ""
            lines.append(f"  {display(file['path'])}{label}")
    for warning in inventory.warnings:
        lines.append(f"  ! {display(warning['path'])}  ({warning['code']})")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = arguments(argv)
    try:
        inventory = scan(Path(args.repo))
        matches = rank(inventory.files, args.terms, args.top_k)
        if args.json:
            report = {
                "schema_version": 1,
                "truncated": inventory.truncated,
                "files": inventory.files,
                "matches": matches,
                "warnings": inventory.warnings,
            }
            output = json.dumps(report, ensure_ascii=False, separators=(",", ":"))
        else:
            output = render_text(inventory, matches, bool(args.terms))
        sys.stdout.buffer.write((output + "\n").encode("utf-8", errors="backslashreplace"))
    except InvalidRoot as exc:
        print(f"patchwork: error: {exc}", file=sys.stderr)
        return 2
    except Exception:  # noqa: BLE001 - The CLI boundary must never expose target data.
        print("patchwork: error: inspection failed unexpectedly", file=sys.stderr)
        return 1
    return 0
