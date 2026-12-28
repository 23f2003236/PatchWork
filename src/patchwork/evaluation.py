"""Paired offline pilot. Keep the scoring oracle outside both strategies."""

import json
import math
import statistics
import tempfile
import time
import uuid
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from .contract import Blocked, digest
from .inventory import scan
from .pilot import CASES
from .proposal import parse_plan, preview_patch
from .ranking import rank, tokens
from .sandbox import REGRESSION
from .verification import fingerprint, load_snapshot, verify
from .workflow import VERSION, identity, implementation_id, orchestrate


def inputs(case, folder, runner):
    root = folder / "repo"
    root.mkdir()
    for name, data in case.files().items():
        (root / name).write_bytes(data)
    regression = folder / "visible.py"
    regression.write_bytes(case.test([case.visible]))
    return {
        "root": root,
        "task": case.issue,
        "paths": [case.path],
        "regression": regression,
        "expected": "behavior",
        "initial": case.plan(case.proposals[0]),
        "repairs": [case.plan(expr) for expr in case.proposals[1:]],
        "mypy": False,
        "runner": runner,
    }


def oracle(case, options, report=None):
    files, excerpts, _ = load_snapshot(
        options["root"], case.issue, [case.path], options["regression"]
    )
    if report:
        candidate = report["candidate"]
        plan = parse_plan(json.dumps(candidate["plan"]), excerpts)
        patch = preview_patch(plan, excerpts, options["root"], patched=files)
        if (
            patch["patch_sha256"] != candidate["patch_sha256"]
            or fingerprint(files) != report["attempts"][-1]["snapshot_sha256"]
        ):
            raise Blocked("SCORING_MISMATCH")
    files[REGRESSION] = case.test(case.hidden)
    return options["runner"].check("regression", files, "behavior")["outcome"]


def preflight(case, runner):
    with tempfile.TemporaryDirectory() as tmp:
        options = inputs(case, Path(tmp), runner)
        options.update(initial=case.plan(case.reference), repairs=[])
        result = verify(**options)
        if (
            not result["verified"]
            or len(result["attempts"]) != 1
            or oracle(case, options) != "EXPECTED_FAILURE"
            or oracle(case, options, result) != "PASS"
        ):
            raise Blocked(result.get("reason", "INVALID_REFERENCE"))
        matches = rank(scan(options["root"]).files, tokens(case.issue), 1)
        return {
            "case": case.name,
            "snapshot_sha256": result["snapshot_sha256"],
            "reference_sha256": result["candidate"]["patch_sha256"],
            "oracle_sha256": digest(case.test(case.hidden)),
            "localized": bool(matches and matches[0]["path"] == case.path),
        }


def trial(case, strategy, runner):
    run_id = uuid.uuid4().hex
    row = {
        "case": case.name,
        "strategy": strategy,
        "run_id": run_id,
        "success": False,
        "attempts": [],
        "oracle": "NOT_RUN",
    }
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        options = inputs(case, folder, runner)
        start = time.perf_counter()
        try:
            if strategy == "loop":
                result = verify(**options)
            else:
                result = orchestrate(**options, run_id=run_id, state_dir=folder / "state")
            row.update(
                status=result["status"],
                attempts=result["attempts"],
                evidence_sha256=result["evidence_sha256"],
                reason=result.get("reason"),
                snapshot_sha256=result["snapshot_sha256"],
            )
            if result["verified"]:
                row["oracle"] = oracle(case, options, result)
                row["success"] = row["oracle"] == "PASS"
        except Blocked as exc:
            row.update(status="BLOCKED", reason=str(exc))
        row["seconds"] = round(time.perf_counter() - start, 3)
    return row


def summarize(rows):
    first_failed = [r for r in rows if r["attempts"] and r["attempts"][0].get("failure")]
    comparable = [
        c
        for r in rows
        for a in r["attempts"]
        for c in a["checks"]
        if c["check"] == "pytest" and c["outcome"] in {"PASS", "FAIL"}
    ]
    times = sorted(r["seconds"] for r in rows)
    return {
        "success": sum(r["success"] for r in rows),
        "scheduled": len(rows),
        "verified": sum(r["oracle"] != "NOT_RUN" for r in rows),
        "first_failed": len(first_failed),
        "recovered": sum(r["success"] for r in first_failed),
        "comparable": len(comparable),
        "regressions": sum(c["outcome"] == "FAIL" for c in comparable),
        "attempt_counts": dict(Counter(str(len(r["attempts"])) for r in rows)),
        "blocked": dict(Counter(r["reason"] for r in rows if r["status"] == "BLOCKED")),
        "median_s": statistics.median(times),
        "p95_s": times[math.ceil(0.95 * len(times)) - 1],
        "model_calls": 0,
        "tokens": 0,
        "unknown_usage": 0,
    }


def evaluate(runner):
    config = {
        "suite": "pilot-v1",
        "workflow": VERSION,
        "repetitions": 1,
        "attempt_limit": 3,
        "timeout_s": runner.timeout,
        "model": "offline-replay",
        "mypy": False,
        "suite_sha256": identity([asdict(c) for c in CASES]),
        "source_sha256": implementation_id(),
    }
    report = {"status": "BLOCKED", "config": config, "fixtures": [], "runs": []}
    try:
        config["image"] = runner.resolve_image()
        report["config_sha256"] = identity(config)
    except Blocked as exc:
        return {**report, "reason": str(exc)}
    for case in CASES:
        try:
            report["fixtures"].append(preflight(case, runner))
        except Blocked as exc:
            return {**report, "reason": str(exc), "preflight_case": case.name}
    report["localization_at_1"] = {
        "hits": sum(f["localized"] for f in report["fixtures"]),
        "cases": len(CASES),
    }
    strategies = ("loop", "graph")
    for index, case in enumerate(CASES):
        for strategy in strategies if index % 2 == 0 else strategies[::-1]:
            report["runs"].append(trial(case, strategy, runner))
    report["metrics"] = {
        s: summarize([r for r in report["runs"] if r["strategy"] == s]) for s in strategies
    }
    report["status"] = "COMPLETE"
    return report
