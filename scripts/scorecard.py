"""Audit heldout-v1 evidence and render a standalone local comparison."""

import argparse
import json
from pathlib import Path

from patchwork.evaluation import paired, summarize
from patchwork.heldout import PIN, manifest
from patchwork.workflow import identity, implementation_id

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "docs/heldout-v1.json"


def require(condition, label):
    if not condition:
        raise ValueError(f"Invalid evidence for {label}")


def audit(report):
    config = report["config"]
    rows = report["runs"]
    require(report["status"] == "COMPLETE" and len(rows) == 60, "schedule")
    require(len({r["run_id"] for r in rows}) == 60, "run IDs")
    require(config["suite"] == "heldout-v1" and config["suite_sha256"] == PIN, "suite")
    require(identity(config) == report["config_sha256"], "configuration")
    require(
        config["providers"] == "disabled"
        and config["model"] == "offline-replay"
        and config["attempt_limit"] == 3
        and config["repetitions"] == 1
        and config["timeout_s"] == 30,
        "controls",
    )
    require(paired(rows) == report["paired"], "pair counts")
    for strategy in ("loop", "graph"):
        metrics = summarize([r for r in rows if r["strategy"] == strategy])
        require(metrics == report["metrics"][strategy], strategy)
    for k, field in [(1, "localized"), (3, "top3")]:
        require(
            report[f"localization_at_{k}"]
            == {"cases": 30, "hits": sum(f[field] for f in report["fixtures"])},
            field,
        )
    outcomes = []
    for i, (pin, fixture) in enumerate(zip(manifest(), report["fixtures"], strict=True)):
        name = pin["case"]
        require(pin.items() <= fixture.items(), name)
        order = ("graph", "loop") if i % 2 else ("loop", "graph")
        for j, strategy in enumerate(order):
            row = rows[2 * i + j]
            require((row["case"], row["strategy"]) == (name, strategy), name)
            require(row["snapshot_sha256"] == pin["snapshot_sha256"], name)
            require(
                [(c["check"], c["outcome"]) for c in row["baseline"]]
                == [("pytest", "PASS"), ("ruff", "PASS"), ("regression", "EXPECTED_FAILURE")],
                name,
            )
            attempts = row["attempts"]
            require(1 <= len(attempts) <= 3 and row["seconds"] >= 0, name)
            if row["verified"]:
                require(
                    row["status"] == ("VERIFIED" if strategy == "loop" else "WAITING_APPROVAL"),
                    name,
                )
                require(row["oracle"] in {"PASS", "FAIL", "EXPECTED_FAILURE"}, name)
                require(
                    [(c["check"], c["outcome"]) for c in attempts[-1]["checks"]]
                    == [("regression", "PASS"), ("pytest", "PASS"), ("ruff", "PASS")],
                    name,
                )
                if strategy == "graph":
                    require(attempts[-1]["review"]["passed"], name)
            else:
                require(row["status"] == "BLOCKED" and row["oracle"] == "NOT_RUN", name)
                require(row["reason"] in {"ATTEMPT_LIMIT", "NO_REPAIR"}, name)
            require(row["success"] == (row["verified"] and row["oracle"] == "PASS"), name)
            outcomes.append(
                (
                    name,
                    strategy,
                    row["status"],
                    row["reason"],
                    row["oracle"],
                    [
                        (
                            a.get("patch_sha256"),
                            a.get("failure"),
                            a.get("review"),
                            [(c["check"], c["outcome"]) for c in a["checks"]],
                        )
                        for a in attempts
                    ],
                )
            )
    return outcomes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--compare", type=Path, help="Check a fresh run against published outcomes"
    )
    args = parser.parse_args()
    report = json.loads(REFERENCE.read_text(encoding="utf-8"))
    expected = audit(report)
    if args.compare:
        current = json.loads(args.compare.read_text(encoding="utf-8-sig"))
        require(current["config"]["source_sha256"] == implementation_id(), "installed source")
        require(audit(current) == expected, "replayed outcomes")
    template = Path(__file__).with_name("scorecard.html").read_text(encoding="utf-8")
    data = json.dumps(report, ensure_ascii=True).replace("<", r"\u003c")
    target = ROOT / "dist" / "scorecard.html"
    target.parent.mkdir(exist_ok=True)
    target.write_text(template.replace("__REPORT__", data), encoding="utf-8")
    print("Verified", len(expected), "scheduled results. Open dist/scorecard.html")


if __name__ == "__main__":
    main()
