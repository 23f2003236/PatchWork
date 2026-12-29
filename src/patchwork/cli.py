"""Command-line interface for offline Python inspection."""

import argparse
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path

from .contract import Blocked, digest, strict_json
from .inventory import InvalidRoot, Inventory, scan
from .proposal import parse_plan, prepare, preview_patch
from .providers import Gateway, Replay
from .ranking import Match, rank, tokens
from .sandbox import DockerRunner
from .verification import verify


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
    propose = commands.add_parser(
        "propose",
        help="Preview a bounded patch on disposable copies",
        allow_abbrev=False,
        description="Propose edits without changing or executing the selected project.",
    )
    propose.add_argument("--repo", required=True, metavar="PATH")
    propose.add_argument("--task", required=True, metavar="TEXT")
    propose.add_argument(
        "--file",
        required=True,
        action="append",
        metavar="RELATIVE_PATH",
        help="Allow an existing Python file (repeat up to three times)",
    )
    propose.add_argument("--json", action="store_true")
    mode = propose.add_mutually_exclusive_group()
    mode.add_argument("--preview", action="store_true", help="Show redacted context locally")
    mode.add_argument("--response", type=Path, help="Replay a saved JSON proposal offline")
    mode.add_argument("--approval", type=Path, help="Opt in to reviewed public-demo routes")
    check = commands.add_parser(
        "verify",
        help="Verify an owned Python fixture in restricted Docker jobs",
        description="Execute checks only on authorized, owned fixtures using the prebuilt Linux runner.",
        allow_abbrev=False,
    )
    check.add_argument("--repo", required=True)
    check.add_argument("--task", required=True)
    check.add_argument(
        "--file", required=True, action="append", help="Allowed path from the proposal"
    )
    check.add_argument(
        "--proposal", required=True, type=Path, help="Phase 2 JSON report or offline response"
    )
    check.add_argument(
        "--regression",
        required=True,
        type=Path,
        help="Single independent pytest case outside the repo",
    )
    check.add_argument(
        "--expect", required=True, help="Exact assertion message required on base"
    )
    check.add_argument(
        "--repair",
        action="append",
        type=Path,
        default=[],
        help="Offline replacement response, up to two",
    )
    check.add_argument("--mypy", action="store_true", help="Require the isolated mypy check")
    check.add_argument("--json", action="store_true")
    flow = commands.add_parser(
        "workflow",
        parents=[check],
        add_help=False,
        allow_abbrev=False,
        help="Run or resume local verification and independent review",
    )
    flow.add_argument("--run-id", required=True)
    flow.add_argument("--state-dir", type=Path, default=Path(".patchwork"))
    flow.add_argument("--resume", action="store_true")
    flow.add_argument(
        "--pause-after",
        choices=("baseline", "reproduce", "implement", "test", "repair", "review"),
    )
    publication = commands.add_parser(
        "publish",
        parents=[check],
        add_help=False,
        allow_abbrev=False,
        help="Review or publish a completed workflow (offline simulation by default)",
        description="Inspect, decide or publish a reviewed run. Live GitHub writes require --live and matching approval.",
    )
    publication.add_argument("--run-id", required=True)
    publication.add_argument("--state-dir", type=Path, default=Path(".patchwork"))
    publication.add_argument(
        "--action",
        choices=("preview", "approve", "reject", "cancel", "publish"),
        default="preview",
    )
    publication.add_argument("--revision", help="Full revision digest from the preview")
    publication.add_argument(
        "--live", action="store_true", help="Use the configured GitHub App"
    )
    publication.add_argument("--github", metavar="OWNER/REPO", help="Explicit live destination")
    publication.add_argument("--base", help="Existing GitHub branch for a live draft")
    publication.add_argument(
        "--prefix", default="", help="Remote subdirectory matching the local snapshot"
    )
    pilot = commands.add_parser(
        "evaluate", allow_abbrev=False, help="Compare offline repair strategies in Docker"
    )
    pilot.add_argument("--json", action="store_true")
    pilot.add_argument("--suite", choices=("pilot", "heldout"), default="pilot")
    pilot.add_argument(
        "--preflight-only",
        action="store_true",
        help="Validate fixtures without scheduling trials",
    )
    args = parser.parse_args(argv)
    if args.command == "evaluate":
        return args
    if not args.repo:
        parser.error("--repo requires a directory")
    if args.command in {"verify", "workflow", "publish"} and len(args.repair) > 2:
        check.error("at most two repair responses")
    if args.command == "publish":
        if args.live and not (args.github and args.base):
            publication.error("--live requires both --github and --base")
        if not args.live and (args.github or args.base or args.prefix):
            publication.error("remote destination flags require --live")
        if args.action != "preview" and not args.revision:
            publication.error("supply --revision from the preview")
        return args
    if args.command in {"propose", "verify", "workflow"}:
        return args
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


def load_input(path: Path) -> str:
    try:
        if path.is_symlink() or not path.is_file():
            raise Blocked("INVALID_INPUT")
        with path.open("rb") as source:
            data = source.read(65537)
        if len(data) > 65536:
            raise Blocked("INPUT_LIMIT")
        return data.decode()
    except (OSError, UnicodeError):
        raise Blocked("INVALID_INPUT") from None


def proposal_report(args) -> dict:
    root = Path(args.repo)
    prompt, excerpts = prepare(root, args.task, args.file)
    if args.preview:
        return {"status": "PREVIEW", "prompt_sha256": digest(prompt.encode()), "prompt": prompt}
    if args.response:
        adapter = Replay(load_input(args.response))
    else:
        if not args.approval:
            raise Blocked("OFFLINE")

        def read_reviews():
            if args.approval.resolve().is_relative_to(root.resolve()):
                raise Blocked("APPROVAL_INSIDE_TARGET")
            reviews = strict_json(load_input(args.approval))
            if not isinstance(reviews, dict):
                raise Blocked("INVALID_APPROVAL")
            return reviews

        adapter = Gateway(os.environ, read_reviews)
    result = adapter.generate(prompt, lambda text: parse_plan(text, excerpts))
    patch = preview_patch(result.value, excerpts, root)
    return {
        "status": "PROPOSED",
        "verified": False,
        "provider": result.provider,
        "model": result.model,
        "requests": result.requests,
        "budget_tokens": result.budget_tokens,
        "plan": asdict(result.value),
        **patch,
    }


def propose_command(args) -> int:
    try:
        report = proposal_report(args)
    except Blocked as exc:
        report = {"status": "BLOCKED", "reason": str(exc)}
    if args.json:
        output = json.dumps(report, ensure_ascii=False)
    elif report["status"] == "BLOCKED":
        output = f"BLOCKED  {report['reason']}"
    elif report["status"] == "PREVIEW":
        output = f"{report['prompt']}\nPrompt SHA-256: {report['prompt_sha256']}"
    else:
        plan = report["plan"]
        output = "\n".join(
            [
                f"PROPOSED  {report['provider']}  |  unverified  |  original unchanged",
                plan["summary"],
                *[f"  - {c}" for c in plan["criteria"]],
                *[
                    f"  {e['path']}:{e['start']}-{e['end']}  {e['reason']}"
                    for e in plan["edits"]
                ],
                "",
                report["diff"].rstrip("\n"),
                f"Patch SHA-256: {report['patch_sha256']}",
            ]
        )
    sys.stdout.buffer.write((output + "\n").encode("utf-8", errors="backslashreplace"))
    return 3 if report["status"] == "BLOCKED" else 0


def publication_command(args) -> int:
    from .publication import publish

    try:
        root = Path(args.repo)
        remote = None
        if args.live:
            from .github import configured

            remote = configured(args.github, args.base, args.prefix, root)
        report = publish(
            root,
            args.task,
            args.file,
            args.regression,
            args.expect,
            load_input(args.proposal),
            repairs=[load_input(path) for path in args.repair],
            mypy=args.mypy,
            runner=DockerRunner(),
            run_id=args.run_id,
            state_dir=args.state_dir,
            action=args.action,
            revision=args.revision,
            remote=remote,
        )
    except Blocked as exc:
        report = {
            "status": "BLOCKED",
            "reason": str(exc),
            "mode": "live" if args.live else "offline",
        }
    except (KeyError, TypeError, ValueError, IndexError, AttributeError):
        report = {"status": "BLOCKED", "reason": "INVALID_PUBLICATION_DATA"}
    if args.json:
        print(json.dumps(report, sort_keys=True))
    elif report["status"] == "BLOCKED":
        print("BLOCKED", report["reason"])
    else:
        target = report["target"]
        print(
            target["mode"].upper(),
            report["status"],
            target["repository"],
            "as",
            target["actor"],
        )
        print("Base", target["base"], target["base_sha"])
        print("Branch", report["branch"])
        print("Files", ", ".join(report["files"]))
        if "diff" in report:
            print(report["body"])
            print(report["diff"].encode("ascii", "backslashreplace").decode())
        print("Revision", report["revision"])
        if "url" in report:
            print(report["url"])
    return 3 if report["status"] == "BLOCKED" else 0


def verify_command(args) -> int:
    try:
        execute = verify
        extra = {}
        if args.command == "workflow":
            from .workflow import orchestrate

            execute = orchestrate
            extra = {
                "run_id": args.run_id,
                "state_dir": args.state_dir,
                "resume": args.resume,
                "pause_after": args.pause_after,
            }
        report = execute(
            Path(args.repo),
            args.task,
            args.file,
            args.regression,
            args.expect,
            load_input(args.proposal),
            repairs=[load_input(path) for path in args.repair],
            mypy=args.mypy,
            runner=DockerRunner(),
            **extra,
        )
    except Blocked as exc:
        report = {"status": "BLOCKED", "reason": str(exc), "verified": False}
    if args.json:
        output = json.dumps(report, ensure_ascii=False)
    else:

        def outcomes(records):
            return "  ".join(
                f"{row['check']}={row['outcome']}"
                + (f" [{row['file']}:{row['line']}]" if "file" in row else "")
                for row in records
            )

        lines = [report["status"] + "  " + report.get("reason", "original unchanged")]
        if report.get("baseline"):
            lines.append("Base       " + outcomes(report["baseline"]))
        for attempt in report.get("attempts", []):
            detail = outcomes(attempt["checks"]) or attempt.get("failure", "rejected")
            lines.append(f"Attempt {attempt['number']}  {detail}  ({attempt['source']})")
            for finding in attempt.get("review", {}).get("findings", []):
                lines.append(
                    f"  Blocking  {finding['code']}  {finding['path']}:{finding['line']}"
                )
        if report.get("run_id"):
            lines.append(
                f"Run {report['run_id']}  |  next {report['next']}  |  evidence {report['evidence_sha256']}"
            )
        if report["verified"]:
            lines.append(report["candidate"]["diff"].rstrip("\n"))
        output = "\n".join(lines)
    sys.stdout.buffer.write((output + "\n").encode("utf-8", errors="backslashreplace"))
    return 0 if report["verified"] or report["status"] == "PAUSED" else 3


def main(argv: list[str] | None = None) -> int:
    args = arguments(argv)
    try:
        if args.command == "publish":
            return publication_command(args)
        if args.command == "evaluate":
            from .evaluation import evaluate

            report = evaluate(DockerRunner(), args.suite, preflight_only=args.preflight_only)
            if args.json:
                print(json.dumps(report, sort_keys=True))
            elif report["status"] == "BLOCKED":
                print("BLOCKED", report.get("preflight_case", ""), report["reason"])
            elif report["status"] == "READY":
                print("READY", len(report["fixtures"]), "validated fixtures")
            else:
                for strategy, metrics in report["metrics"].items():
                    print(
                        strategy, metrics["success"], "successful out of", metrics["scheduled"]
                    )
            return 0 if report["status"] in {"READY", "COMPLETE"} else 3
        if args.command in {"verify", "workflow"}:
            return verify_command(args)
        if args.command == "propose":
            return propose_command(args)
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
        print("patchwork: error: command failed unexpectedly", file=sys.stderr)
        return 1
    return 0
