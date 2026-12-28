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


class Verification:
    """One immutable input snapshot. Both the local loop and graph use these steps."""

    def __init__(
        self, root, task, paths, regression, expected, initial, *, repairs, mypy, runner
    ):
        if (
            len(repairs) > 2
            or not re.fullmatch(r"[a-zA-Z0-9_. -]{1,100}", expected)
            or not expected.strip()
        ):
            raise Blocked("INVALID_REQUEST")
        self.root = root
        self.files, self.excerpts, self.test = load_snapshot(root, task, paths, regression)
        self.base = {name: digest(item.original) for name, item in self.excerpts.items()}
        self.expected = expected
        self.proposal = strict_json(initial)
        if not isinstance(self.proposal, dict):
            raise Blocked("INVALID_PROPOSAL")
        self.bound = "status" in self.proposal
        if self.bound:
            if (
                self.proposal.get("status") != "PROPOSED"
                or self.proposal.get("base_sha256") != self.base
            ):
                raise Blocked("STALE_PROPOSAL")
            initial = json.dumps(self.proposal.get("plan"))
        self.initial = initial
        self.repairs = repairs
        self.mypy = mypy
        self.checks = ["pytest", "ruff"] + (["mypy"] if mypy else [])
        self.runner = runner
        self.cache = {}
        self.identity = {
            "snapshot_sha256": fingerprint(self.files),
            "base_sha256": self.base,
            "regression_sha256": digest(self.test),
            "expected": expected,
            "mypy": mypy,
        }

    def start(self):
        return {
            "baseline": [],
            "attempts": [],
            "stage": "baseline",
            "status": "RUNNING",
            "reason": "",
        }

    def candidate(self, attempts, number):
        """Rebuild private edit contents deterministically from the pinned original inputs."""
        if number in self.cache:
            return self.cache[number]
        if number == 1:
            text = self.initial
        elif number - 2 < len(self.repairs):
            text = self.repairs[number - 2]
        else:
            previous = self.candidate(attempts, number - 1)[0]
            seen = {
                edit.after
                for index in range(1, number)
                if attempts[index - 1].get("patch_sha256")
                for edit in self.candidate(attempts, index)[0].edits
            }
            text = operator_repair(previous, seen, attempts[number - 2]["failure"])
            if text is None:
                raise Blocked("NO_REPAIR")
        plan = parse_plan(text, self.excerpts)
        changed = {}
        patch = preview_patch(plan, self.excerpts, self.root, patched=changed)
        if (
            number == 1
            and self.bound
            and any(patch[k] != self.proposal.get(k) for k in ("patch_sha256", "diff"))
        ):
            raise Blocked("PATCH_MISMATCH")
        patched = {**self.files, **changed}
        attempt = attempts[number - 1]
        if "patch_sha256" in attempt and (
            attempt["patch_sha256"] != patch["patch_sha256"]
            or attempt["snapshot_sha256"] != fingerprint(patched)
        ):
            raise Blocked("CANDIDATE_CHANGED")
        self.cache[number] = plan, patch, patched
        return self.cache[number]

    def run_check(self, state, name, sources, records):
        inputs = {**sources, REGRESSION: self.test} if name == "regression" else dict(sources)
        try:
            result = self.runner.check(
                name, inputs, self.expected if name == "regression" else ""
            )
        except Blocked as exc:
            records.append({"check": name, "outcome": str(exc)})
            raise
        if state["attempts"]:
            if name in {"regression", "pytest"}:
                base = next(row for row in state["baseline"] if row["check"] == name)
                if result["suite"] != base["suite"]:
                    records.append(result)
                    raise Blocked("SUITE_CHANGED")
            if result["outcome"] == "EXPECTED_FAILURE":
                result = {**result, "outcome": "FAIL"}
        records.append(result)
        return result["outcome"]

    def baseline(self, state):
        records = state["baseline"]
        name = self.checks[len(records)]
        if self.run_check(state, name, self.files, records) != "PASS":
            raise Blocked("BASELINE_FAILED")
        return "reproduce" if len(records) == len(self.checks) else "baseline"

    def reproduce(self, state):
        if (
            self.run_check(state, "regression", self.files, state["baseline"])
            != "EXPECTED_FAILURE"
        ):
            raise Blocked("NOT_REPRODUCED")
        return "implement"

    def implement(self, state):
        attempts = state["attempts"]
        number = len(attempts) + 1
        source = (
            ("proposal" if self.bound else "replay")
            if number == 1
            else ("repair_replay" if number - 2 < len(self.repairs) else "operator_search")
        )
        attempt = {"number": number, "source": source, "checks": []}
        attempts.append(attempt)
        try:
            _, patch, patched = self.candidate(attempts, number)
        except Blocked as exc:
            attempt["failure"] = str(exc)
            if str(exc) in {
                "OUT_OF_SCOPE",
                "SENSITIVE_EDIT",
                "SENSITIVE_DIFF",
                "NO_SEPARATE_WORKSPACE",
                "PATCH_MISMATCH",
                "CANDIDATE_CHANGED",
            }:
                raise
            return "repair"
        attempt.update(patch_sha256=patch["patch_sha256"], snapshot_sha256=fingerprint(patched))
        return "test"

    def test_candidate(self, state):
        attempts = state["attempts"]
        attempt = attempts[-1]
        patched = self.candidate(attempts, len(attempts))[2]
        checks = ["regression", *self.checks]
        records = attempt["checks"]
        name = checks[len(records)]
        if self.run_check(state, name, patched, records) != "PASS":
            attempt["failure"] = name.upper() + "_FAILED"
            return "repair"
        return "review" if len(records) == len(checks) else "test"

    def repair(self, state):
        attempts = state["attempts"]
        number = len(attempts)
        if number >= 3:
            raise Blocked("ATTEMPT_LIMIT")
        if number > len(self.repairs):
            if not attempts[-1].get("patch_sha256"):
                raise Blocked("NO_REPAIR")
            # Check availability without counting an absent proposal as an attempt.
            seen = {
                e.after
                for a in attempts
                if "patch_sha256" in a
                for e in self.candidate(attempts, a["number"])[0].edits
            }
            if (
                operator_repair(
                    self.candidate(attempts, number)[0], seen, attempts[-1]["failure"]
                )
                is None
            ):
                raise Blocked("NO_REPAIR")
        return "implement"

    def advance(self, state):
        steps = {
            "baseline": self.baseline,
            "reproduce": self.reproduce,
            "implement": self.implement,
            "test": self.test_candidate,
            "repair": self.repair,
        }
        try:
            state["stage"] = steps[state["stage"]](state)
        except Blocked as exc:
            state.update(status="BLOCKED", reason=str(exc), stage="done")
        except OSError:
            state.update(status="BLOCKED", reason="WORKSPACE_IO", stage="done")

    def report(self, state):
        status = state["status"]
        attempts = state["attempts"]
        report = {
            **self.identity,
            "status": status,
            "verified": status in {"VERIFIED", "WAITING_APPROVAL"},
            "baseline": state["baseline"],
            "attempts": attempts,
            "image": self.runner.image,
        }
        if state["reason"]:
            report["reason"] = state["reason"]
        for attempt in reversed(attempts):
            if "patch_sha256" in attempt:
                number = attempt["number"]
                plan, patch, _ = self.candidate(attempts, number)
                report["candidate"] = {**patch, "plan": asdict(plan), "attempt": number}
                break
        report["evidence_sha256"] = digest(json.dumps(report, sort_keys=True).encode())
        return report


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
    try:
        session = Verification(
            root,
            task,
            paths,
            regression,
            expected,
            initial,
            repairs=repairs,
            mypy=mypy,
            runner=runner,
        )
    except (Blocked, OSError) as exc:
        report = {
            "status": "BLOCKED",
            "verified": False,
            "baseline": [],
            "attempts": [],
            "mypy": mypy,
            "image": runner.image,
            "reason": str(exc) if isinstance(exc, Blocked) else "WORKSPACE_IO",
        }
        report["evidence_sha256"] = digest(json.dumps(report, sort_keys=True).encode())
        return report
    state = session.start()
    while state["stage"] not in {"review", "done"}:
        session.advance(state)
    if state["stage"] == "review":
        state["status"] = "VERIFIED"
    return session.report(state)
