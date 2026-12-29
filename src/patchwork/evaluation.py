"""Paired offline trials. Keep the scoring oracle outside both strategies."""

import json
import math
import platform
import statistics
import tempfile
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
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
        matches = rank(scan(options["root"]).files, tokens(case.issue), 3)
        return {
            "case": case.name,
            "snapshot_sha256": result["snapshot_sha256"],
            "reference_sha256": result["candidate"]["patch_sha256"],
            "oracle_sha256": digest(case.test(case.hidden)),
            "localized": bool(matches and matches[0]["path"] == case.path),
            "top3": any(m["path"] == case.path for m in matches),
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
        "verified": False,
    }
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        options = inputs(case, folder, runner)
        start = time.perf_counter()
        try:
            if strategy == "loop":
                result = verify(**options)
            else:
                # Frozen v1 studies always replay the original reviewer.
                result = orchestrate(
                    **options, run_id=run_id, state_dir=folder / "state", legacy=True
                )
            row.update(
                status=result["status"],
                baseline=result["baseline"],
                attempts=result["attempts"],
                evidence_sha256=result["evidence_sha256"],
                reason=result.get("reason"),
                snapshot_sha256=result.get("snapshot_sha256"),
                verified=result["verified"],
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
        "verified": sum(r.get("verified", r["oracle"] != "NOT_RUN") for r in rows),
        "hidden_failures": sum(r["oracle"] in {"EXPECTED_FAILURE", "FAIL"} for r in rows),
        "human_acceptance": None,
        "failed": dict(
            Counter(r["reason"] for r in rows if r["status"] == "FAILED" and r.get("reason"))
        ),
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


def paired(rows):
    by_case = {}
    for row in rows:
        arms = by_case.setdefault(row["case"], {})
        if row["strategy"] in arms:
            raise Blocked("DUPLICATE_ARM")
        arms[row["strategy"]] = row["success"]
    counts = dict.fromkeys(["both", "loop_only", "graph_only", "neither"], 0)
    for arms in by_case.values():
        if set(arms) != {"loop", "graph"}:
            raise Blocked("INCOMPLETE_PAIR")
        wins = [s for s in arms if arms[s]]
        key = "neither" if not wins else "both" if len(wins) == 2 else wins[0] + "_only"
        counts[key] += 1
    return counts


def scheduled(case, strategy, runner):
    start = time.perf_counter()
    try:
        return trial(case, strategy, runner)
    except Exception as exc:  # noqa: BLE001 - isolate a failed trial at the scheduling boundary
        # Preserve the denominator and omit raw exceptions, paths and file contents.
        return {
            "case": case.name,
            "strategy": strategy,
            "run_id": uuid.uuid4().hex,
            "status": "FAILED",
            "reason": "WORKSPACE_IO" if isinstance(exc, OSError) else "TRIAL_ERROR",
            "oracle": "NOT_RUN",
            "success": False,
            "attempts": [],
            "seconds": round(time.perf_counter() - start, 3),
        }


def evaluate(runner, suite="pilot", *, preflight_only=False):
    if suite == "heldout":
        from .heldout import HELDOUT, manifest

        cases, workers = HELDOUT, 4
        try:
            pins = manifest()
        except Blocked as exc:
            return {"status": "BLOCKED", "reason": str(exc), "runs": [], "fixtures": []}
        suite_hash = identity(pins)
    elif suite == "pilot":
        cases, workers = CASES, 1
        suite_hash = identity([asdict(c) for c in cases])
    else:
        raise Blocked("UNKNOWN_SUITE")
    config = {
        "suite": suite + "-v1",
        "workflow": VERSION,
        "reviewer": "legacy-v1",
        "repetitions": 1,
        "attempt_limit": 3,
        "timeout_s": runner.timeout,
        "model": "offline-replay",
        "providers": "disabled",
        "mypy": False,
        "suite_sha256": suite_hash,
        "source_sha256": implementation_id(),
        "python": platform.python_version(),
        "host": platform.system(),
        "parallel_pairs": workers,
        "checks": ["pytest", "ruff", "regression"],
        "expected_failure": "behavior",
        "cleanup": "disposable directory and container",
        "order": "loop first on odd positions, graph first on even",
    }
    report = {"status": "BLOCKED", "config": config, "fixtures": [], "runs": []}
    try:
        config["image"] = runner.resolve_image()
        report["config_sha256"] = identity(config)
    except Blocked as exc:
        return {**report, "reason": str(exc)}

    def check(case):
        try:
            return preflight(case, runner)
        except (Blocked, OSError) as exc:
            return {
                "case": case.name,
                "error": str(exc) if isinstance(exc, Blocked) else "WORKSPACE_IO",
            }

    strategies = ("loop", "graph")

    def compare(item):
        index, case = item
        order = strategies if index % 2 == 0 else strategies[::-1]
        return [scheduled(case, s, runner) for s in order]

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for index, fixture in enumerate(pool.map(check, cases)):
            if "error" in fixture:
                return {**report, "reason": fixture["error"], "preflight_case": fixture["case"]}
            if suite == "heldout":
                fixture = {**pins[index], **fixture}
            report["fixtures"].append(fixture)
        for k, label in [(1, "localized"), (3, "top3")]:
            report[f"localization_at_{k}"] = {
                "hits": sum(f[label] for f in report["fixtures"]),
                "cases": len(cases),
            }
        if preflight_only:
            return {**report, "status": "READY"}
        for pair in pool.map(compare, enumerate(cases)):
            report["runs"].extend(pair)

    report["metrics"] = {
        s: summarize([r for r in report["runs"] if r["strategy"] == s]) for s in strategies
    }
    report["paired"] = paired(report["runs"])
    report["status"] = "COMPLETE"
    return report
