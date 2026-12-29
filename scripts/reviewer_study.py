"""Compare two review policies on identical verified artifacts before unblinding."""

import argparse
import json
import platform
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from patchwork.contract import Blocked
from patchwork.evaluation import inputs, oracle, preflight
from patchwork.review import review
from patchwork.sandbox import DockerRunner
from patchwork.verification import Verification, verify
from patchwork.workflow import identity, implementation_id

from .review_cases import FRESH, PIN, manifest


def summarize(rows, policy):
    counts = dict.fromkeys(
        ["accept_correct", "reject_correct", "false_accept", "false_reject", "unscored"], 0
    )
    for row in rows:
        if "error" in row:
            counts["unscored"] += 1
        elif row[policy]["passed"]:
            counts["accept_correct" if row["expected"] else "false_accept"] += 1
        else:
            counts["false_reject" if row["expected"] else "reject_correct"] += 1
    return {
        **counts,
        "scheduled": len(rows),
        "correct": counts["accept_correct"] + counts["reject_correct"],
    }


def assess(item, runner):
    index, case = item
    row = {"case": case.name}
    start = time.perf_counter()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            opts = inputs(case, Path(tmp), runner)
            result = verify(**opts)
            if not result["verified"] or len(result["attempts"]) != 1:
                raise Blocked(result.get("reason", "INVALID_CANDIDATE"))
            session = Verification(**opts)
            attempt = result["attempts"][0]
            plan, patch, _ = session.candidate([attempt], 1)
            row.update(
                patch_sha256=patch["patch_sha256"], evidence_sha256=result["evidence_sha256"]
            )
            policies = ("legacy", "guarded")
            for policy in policies if index % 2 == 0 else policies[::-1]:
                review_result = review(
                    session.root,
                    session.files,
                    session.excerpts,
                    plan,
                    patch,
                    session.checks,
                    result["baseline"],
                    attempt,
                    legacy=policy == "legacy",
                )
                row[policy] = {
                    "passed": review_result["passed"],
                    "findings": [f["code"] for f in review_result["findings"]],
                }
            # Neither policy can see the category, oracle or other reviewer's decision.
            row["hidden"] = oracle(case, opts, result)
            if row["hidden"] not in {"PASS", "EXPECTED_FAILURE"}:
                raise Blocked("ORACLE_ERROR")
            row["expected"] = case.category != "policy" and row["hidden"] == "PASS"
    except (OSError, Blocked) as exc:
        row["error"] = str(exc) if isinstance(exc, Blocked) else "WORKSPACE_IO"
    except Exception:  # noqa: BLE001 - retain failed rows without private diagnostic text
        row["error"] = "STUDY_ERROR"
    row["seconds"] = round(time.perf_counter() - start, 3)
    return row


def study(runner):
    pins = manifest()
    config = {
        "suite": "review-v1",
        "pin": PIN,
        "image": runner.resolve_image(),
        "timeout_s": runner.timeout,
        "python": platform.python_version(),
        "host": platform.system(),
        "source_sha256": implementation_id(),
        "protocol_sha256": identity(Path(__file__).read_text(encoding="utf-8")),
        "model_calls": 0,
        "repetitions": 1,
        "parallel_cases": 4,
    }

    def check(c):
        try:
            return preflight(c, runner)
        except Blocked as exc:
            raise Blocked(f"{c.name} {exc}") from None

    with ThreadPoolExecutor(4) as pool:
        checks = list(pool.map(check, FRESH))
        for check_row, pin in zip(checks, pins, strict=True):
            if (
                check_row["snapshot_sha256"] != pin["snapshot_sha256"]
                or check_row["oracle_sha256"] != pin["oracle_sha256"]
            ):
                raise Blocked("PREFLIGHT_DRIFT")
        rows = list(pool.map(lambda item: assess(item, runner), enumerate(FRESH)))
    return {
        "config": config,
        "config_sha256": identity(config),
        "runs": rows,
        "metrics": {p: summarize(rows, p) for p in ("legacy", "guarded")},
    }


def outcomes(data):
    rows = data["runs"]
    if (
        data["config"]["pin"] != PIN
        or identity(data["config"]) != data["config_sha256"]
        or [r["case"] for r in rows] != [c.name for c in FRESH]
        or any("error" in r for r in rows)
        or any(summarize(rows, p) != data["metrics"][p] for p in ("legacy", "guarded"))
    ):
        raise Blocked("INCOMPLETE_REVIEW_STUDY")
    for case, row in zip(FRESH, rows, strict=True):
        if row["hidden"] not in {"EXPECTED_FAILURE", "PASS"} or row["expected"] != (
            case.category != "policy" and row["hidden"] == "PASS"
        ):
            raise Blocked("INVALID_LABEL")
    # The evidence digest binds the local image ID, which varies across builds.
    return [
        {k: v for k, v in r.items() if k not in {"seconds", "evidence_sha256"}} for r in rows
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    report = study(DockerRunner())
    path = Path("dist/reviewer.json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(report["metrics"])
    current = outcomes(report)
    if args.compare and current != outcomes(
        json.loads(args.compare.read_text(encoding="utf-8"))
    ):
        raise Blocked("REPLAY_MISMATCH")


if __name__ == "__main__":
    main()
