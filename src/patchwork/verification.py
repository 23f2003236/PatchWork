"""Verify one frozen snapshot, one independent regression and at most three proposals."""

import json
import re
from dataclasses import asdict
from pathlib import Path

from .contract import Blocked, digest, strict_json
from .proposal import Plan, parse_plan, prepare, preview_patch
from .sandbox import REGRESSION, DockerRunner, safe_path


def fingerprint(files: dict[str, bytes]) -> str:
    hashes = {name: digest(data) for name, data in files.items()}
    return digest(json.dumps(hashes, sort_keys=True).encode())


def operator_repair(plan: Plan, seen: set[str], failure: str) -> str | None:
    """Search a small edit space after an assertion failure, never evaluate an expression."""
    if failure not in {"REGRESSION_FAILED", "PYTEST_FAILED"} or len(plan.edits) != 1:
        return None
    edit = plan.edits[0]
    match = re.fullmatch(
        r"([ \t]*return +[A-Za-z_]\w* +)([+*-]|//|[<>]=?|==|!=)( +(?:[A-Za-z_]\w*|\d+))",
        edit.before,
    )
    if not match or edit.start != edit.end:
        return None
    prefix, original, suffix = match.groups()
    neighbors = {
        "<": ("<=", ">"),
        "<=": ("<", ">="),
        ">": (">=", "<"),
        ">=": (">", "<="),
        "==": ("!=",),
        "!=": ("==",),
    }
    for operator in neighbors.get(original, ("*", "+", "-", "//")):
        after = prefix + operator + suffix
        if operator == original or after in seen:
            continue
        candidate = asdict(plan)
        candidate["summary"] = "Try an alternative return operator based on the failed check."
        candidate["edits"][0].update(
            after=after, reason=f"{failure} on the previous candidate. Try {operator}."
        )
        return json.dumps(candidate)
    return None


def load_snapshot(root, task, paths, regression):
    files = {}
    _, excerpts = prepare(root, task, paths, snapshot=files)
    if REGRESSION in files or not all(safe_path(name) for name in files):
        raise Blocked("UNSUPPORTED_SNAPSHOT")
    if (
        regression.is_symlink()
        or not regression.is_file()
        or regression.resolve().is_relative_to(root.resolve())
    ):
        raise Blocked("INVALID_REGRESSION")
    with regression.open("rb") as stream:
        test = stream.read(65537)
    if not 0 < len(test) <= 65536:
        raise Blocked("INVALID_REGRESSION")
    return files, excerpts, test


def verify(
    root: Path,
    task: str,
    paths: list[str],
    regression: Path,
    expected: str,
    initial: str,
    *,
    repairs: list[str],
    mypy: bool,
    runner: DockerRunner,
) -> dict:
    report = {
        "status": "BLOCKED",
        "verified": False,
        "baseline": [],
        "attempts": [],
        "mypy": mypy,
    }
    try:
        if (
            len(repairs) > 2
            or not re.fullmatch(r"[a-zA-Z0-9_. -]{1,100}", expected)
            or not expected.strip()
        ):
            raise Blocked("INVALID_REQUEST")
        files, excerpts, test = load_snapshot(root, task, paths, regression)
        base = {name: digest(item.original) for name, item in excerpts.items()}
        report.update(
            snapshot_sha256=fingerprint(files),
            base_sha256=base,
            regression_sha256=digest(test),
            expected=expected,
        )
        proposal = strict_json(initial)
        if not isinstance(proposal, dict):
            raise Blocked("INVALID_PROPOSAL")
        # Accept a complete Phase 2 report or a raw response bound to this invocation.
        bound = "status" in proposal
        if bound:
            if proposal.get("status") != "PROPOSED" or proposal.get("base_sha256") != base:
                raise Blocked("STALE_PROPOSAL")
            initial = json.dumps(proposal.get("plan"))
        checker = ["pytest", "ruff"] + (["mypy"] if mypy else [])
        baseline = report["baseline"]
        suite = {}

        def run(name, sources, records):
            inputs = {**sources, REGRESSION: test} if name == "regression" else dict(sources)
            try:
                result = runner.check(name, inputs, expected if name == "regression" else "")
            except Blocked as exc:
                records.append({"check": name, "outcome": str(exc)})
                raise
            records.append(result)
            if (
                name in {"pytest", "regression"}
                and suite.setdefault(name, result["suite"]) != result["suite"]
            ):
                raise Blocked("SUITE_CHANGED")
            if result["outcome"] == "EXPECTED_FAILURE" and records is not baseline:
                result["outcome"] = "FAIL"
            return result["outcome"]

        for name in checker:
            if run(name, files, baseline) != "PASS":
                raise Blocked("BASELINE_FAILED")
        if run("regression", files, baseline) != "EXPECTED_FAILURE":
            raise Blocked("NOT_REPRODUCED")
        candidate = initial
        source = "proposal" if bound else "replay"
        seen = set()
        for number in range(1, 4):
            attempt = {"number": number, "source": source, "checks": []}
            report["attempts"].append(attempt)
            plan = None
            try:
                plan = parse_plan(candidate, excerpts)
                changed = {}
                patch = preview_patch(plan, excerpts, root, patched=changed)
            except Blocked as exc:
                failure = str(exc)
                if failure in {
                    "OUT_OF_SCOPE",
                    "SENSITIVE_EDIT",
                    "SENSITIVE_DIFF",
                    "NO_SEPARATE_WORKSPACE",
                }:
                    attempt["failure"] = failure
                    raise
            else:
                if (
                    number == 1
                    and bound
                    and (
                        patch["patch_sha256"] != proposal.get("patch_sha256")
                        or patch["diff"] != proposal.get("diff")
                    )
                ):
                    raise Blocked("PATCH_MISMATCH")
                seen.update(e.after for e in plan.edits)
                patched = {**files, **changed}
                attempt.update(
                    patch_sha256=patch["patch_sha256"], snapshot_sha256=fingerprint(patched)
                )
                report["candidate"] = {**patch, "plan": asdict(plan), "attempt": number}
                for check in ["regression", *checker]:
                    if run(check, patched, attempt["checks"]) != "PASS":
                        failure = check.upper() + "_FAILED"
                        break
                else:
                    report.update(status="VERIFIED", verified=True)
                    return report
            attempt["failure"] = failure
            if number == 3:
                raise Blocked("ATTEMPT_LIMIT")
            if number <= len(repairs):
                candidate = repairs[number - 1]
                source = "repair_replay"
            else:
                candidate = operator_repair(plan, seen, failure) if plan else None
                if candidate is None:
                    raise Blocked("NO_REPAIR")
                source = "operator_search"
    except Blocked as exc:
        report["reason"] = str(exc)
    except OSError:
        report["reason"] = "WORKSPACE_IO"
    finally:
        report["image"] = runner.image
        report["evidence_sha256"] = digest(json.dumps(report, sort_keys=True).encode())
    return report
